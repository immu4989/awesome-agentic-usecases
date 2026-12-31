"""Exercise a reviewed, fixed source inventory away from the development checkout."""
from io import BytesIO
import os
from pathlib import Path
import socket
import subprocess
import sys
from unittest.mock import patch
from zipfile import ZIP_STORED, ZipFile

import pytest


ROOT = Path(__file__).resolve().parents[2]
if sys.version_info < (3, 11) or not (ROOT / 'docs/pilot_replay_inventory.py').is_file():
    pytest.skip('offline replay source builder requires a Python 3.11+ checkout', allow_module_level=True)

# A new publication member needs explicit review here, not just a name in the producer.
MODULES = """__init__ agent_bom agent_loop authority_html burden_demo burden_review case_mix
case_mix_decomposition case_mix_demo contract_runtime cost coverage_review decision_gate delegation
eval_audit eval_budget eval_budget_gate eval_compare eval_csv eval_csv_review eval_diagnostics
eval_failure_bound eval_failure_pack eval_import eval_operations eval_otlp eval_otlp_review
eval_pack eval_policy eval_repeatability eval_retries eval_retry_review eval_routing
eval_service_contract_diff eval_service_review eval_service_traces evaluation_context
evaluator_workbook evidence_bag exposure_review grader_demo grader_exposure grader_exposure_demo
grader_pack grader_review grader_sensitivity inspect_pack intake_review lifecycle_cost
lifecycle_demo outcome_demo outcome_monitor outcome_revision outcome_revision_demo pilot_flow
pilot_flow_analysis pilot_window pilot_window_analysis pilot_window_demo public_value
public_value_review queue_pack reference_review referral_review report report_html reporting
review_queue runner service_challenge service_reproducer workbook_archive workbook_html""".split()
TOOLS = """pilot_access pilot_access_html pilot_access_inputs pilot_brief pilot_brief_demo pilot_brief_html
pilot_brief_sensitivity pilot_capacity pilot_capacity_html pilot_capacity_math pilot_field_guide
pilot_field_guide_html pilot_pricing pilot_pricing_html pilot_pricing_math pilot_review_cli
pilot_strata pilot_strata_demo pilot_strata_html pilot_strata_math pilot_time pilot_time_demo
pilot_time_html pilot_time_math receive_workbook replay_pilot_pair""".split()
APPROVED = {'LICENSE', 'docs/OFFLINE_REPLAY.md', 'harness/examples/evaluation-review/review_queue.py',
            'harness/examples/evaluation-review/routing_workload.py',
            *(f'harness/src/aau_harness/{name}.py' for name in MODULES),
            *(f'harness/tools/{name}.py' for name in TOOLS)}
PREFIX = 'pilot-replay/'
DIRECTORIES = {'', 'docs/', 'harness/', 'harness/src/', 'harness/src/aau_harness/', 'harness/tools/',
               'harness/examples/', 'harness/examples/evaluation-review/'}


@pytest.fixture(scope='module')
def producer():
    with patch.object(sys, 'path', [str(ROOT / 'docs'), *sys.path]), patch.dict(sys.modules):
        import pilot_replay_inventory
        return pilot_replay_inventory


def stage(folder, files):
    for name in APPROVED:  # Never derive output paths from archive names.
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as stream:
            stream.write(files[name])
    return folder


@pytest.fixture(scope='module')
def payload(producer):
    assert isinstance(producer.MEMBERS, tuple)
    assert set(producer.MEMBERS) == APPROVED and len(producer.MEMBERS) == len(APPROVED) == 103
    raw = producer.archive_bytes(ROOT)
    # Only inspect bytes generated here, never externally supplied archives.
    with ZipFile(BytesIO(raw)) as archive:
        assert archive.namelist() == sorted(PREFIX + name for name in APPROVED | DIRECTORIES)
        assert archive.comment == b''
        for info in archive.infolist():
            assert info.date_time == (1980, 1, 1, 0, 0, 0) and info.create_system == 3
            assert info.compress_type == ZIP_STORED and not info.flag_bits
            assert not info.extra and not info.comment
            assert info.external_attr >> 16 == (0o40755 if info.is_dir() else 0o100644)
            assert info.file_size == 0 if info.is_dir() else 0 < info.file_size <= 2_000_000
        files = {name: archive.read(PREFIX + name) for name in APPROVED}
    assert files == {name: (ROOT / name).read_bytes() for name in APPROVED}
    return files


@pytest.fixture
def copy(tmp_path, payload):
    return stage(tmp_path.resolve() / 'source only', payload)


def test_only_selected_source_bytes_affect_the_download(producer, copy):
    expected = producer.archive_bytes(ROOT)
    source = copy / 'harness/tools/replay_pilot_pair.py'
    source.chmod(0o700)
    os.utime(source, (1_000_000_000, 1_000_000_000))
    for name in ('harness/tools/unreviewed.py', 'evaluator-start.zip', 'pilot-field-guide.zip', 'private.json'):
        (copy / name).write_bytes(b'not for publication')
    assert producer.archive_bytes(copy) == expected
    changed = source.read_bytes().replace(b'\n', b'\r\n')
    source.write_bytes(changed)
    updated = producer.archive_bytes(copy)
    assert updated != expected
    with ZipFile(BytesIO(updated)) as archive:
        assert archive.read(PREFIX + 'harness/tools/replay_pilot_pair.py') == changed


def test_encoder_cannot_discover_execute_or_extract_inputs(producer, copy, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('packaging must only read the approved source paths')

    (copy / 'harness/tools/replay_pilot_pair.py').write_bytes(b'raise AssertionError("not data")\n')
    for owner, key in [(os, 'scandir'), (os, 'listdir'), (subprocess, 'Popen'),
                       (socket.socket, 'connect'), (ZipFile, 'extract'), (ZipFile, 'extractall')]:
        monkeypatch.setattr(owner, key, forbidden)
    assert producer.archive_bytes(copy)


@pytest.mark.parametrize('defect', ['file-link', 'parent-link', 'hard-link', 'empty', 'oversize', 'missing'])
def test_changed_source_inventory_is_refused(producer, copy, defect):
    path = copy / ('harness/tools' if defect == 'parent-link' else 'LICENSE')
    other = path.rename(copy.parent / 'original')
    if defect.endswith('-link'):
        try:
            if defect == 'hard-link':
                os.link(other, path)
            else:
                path.symlink_to(other, target_is_directory=other.is_dir())
        except OSError:
            pytest.skip('link creation is not available on this platform')
    elif defect == 'empty':
        path.touch()
    elif defect == 'oversize':
        path.write_bytes(b'x' * 2_000_001)
    with pytest.raises((ValueError, OSError)):
        producer.archive_bytes(copy)


def test_isolated_receiver_uses_only_its_own_sources_even_when_checkout_is_available(copy):
    cwd = copy.parent / 'unrelated office directory'
    cwd.mkdir()
    env = {k: v for k, v in os.environ.items() if k in {'SystemRoot', 'SYSTEMROOT', 'TMPDIR', 'TEMP', 'TMP'}}
    env.update(PATH='', PYTHONPATH=os.pathsep.join(map(str, (ROOT / 'harness/src', ROOT / 'harness/tools'))))

    def guide(source, *args):
        return subprocess.run([sys.executable, '-I', '-B', '-S', source / 'harness/tools/pilot_field_guide.py', *args],
                              cwd=cwd, env=env, capture_output=True, text=True, timeout=60)

    # Build separately, then receive from the exact source-only publication. The guide
    # needs both workbook_archive's encoder and the queue fixtures loaded via run_path.
    built = guide(ROOT, 'build', '--out', 'site')
    assert built.returncode == 0, built.stderr
    args = ('receive', 'site/pilot-field-guide.zip', '--out')
    received = guide(copy, *args, 'intact')
    assert received.returncode == 0 and (cwd / 'intact/START_HERE.html').is_file(), received.stderr
    checked = guide(copy, 'verify-folder', 'intact')
    assert checked.returncode == 0, checked.stderr
    (copy / 'harness/src/aau_harness/workbook_archive.py').rename(cwd / 'workbook_archive.py')
    rejected = guide(copy, *args, 'incomplete')
    assert rejected.returncode != 0 and not (cwd / 'incomplete').exists()
    assert not list(copy.rglob('__pycache__')) and not (copy / '.git').exists()
