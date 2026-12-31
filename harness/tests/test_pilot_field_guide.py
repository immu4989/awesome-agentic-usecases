"""A public, portable evidence book must match all independent family replays."""
import json
import shutil
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import pytest


TOOLS = Path(__file__).resolve().parents[1] / 'tools'
GUIDE = TOOLS / 'pilot_field_guide.py'
ARCHIVE = 'pilot-field-guide.zip'
CASES = {
    'brief': 'tradeoff partial placement consistent',
    'strata': 'reversal missing gap hidden-loss consistent',
    'time': 'reopened continuous partial at-deadline after-deadline',
    'pricing': 'surge even unknown-timing unknown-exit fixed',
    'capacity': 'pressure order fits fragmented packing unknown',
    'access': 'matched retry-shift assisted-handoff unknown-history not-started',
}
pytestmark = pytest.mark.skipif(sys.version_info < (3, 11) or not GUIDE.is_file(),
                                reason='pilot field guide requires a trusted Python 3.11+ checkout')


def run(root, *args, tool=GUIDE, expect=0):
    result = subprocess.run([sys.executable, '-I', '-B', '-S', str(tool), *map(str, args)],
                            capture_output=True, text=True, cwd=root, timeout=60)
    assert result.returncode == expect, (result.stdout, result.stderr)
    if expect == 2:
        assert not result.stdout and result.stderr
        assert not any(word in result.stderr for word in ('Traceback', str(root), 'private-marker'))


@pytest.fixture(scope='module')
def delivery(tmp_path_factory):
    root = tmp_path_factory.mktemp('field guide').resolve()
    run(root, 'build', '--out', 'site')
    run(root, 'verify', root / 'site' / ARCHIVE)
    run(root, 'receive', root / 'site' / ARCHIVE, '--out', 'meeting')
    run(root, 'verify-folder', 'meeting')
    return root


def test_one_archive_reproduces_all_standalone_demos_and_preview_bytes(delivery):
    site, meeting = delivery / 'site', delivery / 'meeting'
    assert {p.name for p in site.iterdir()} == {'index.html', 'worksheet.html', 'reports', ARCHIVE, 'SHA256SUMS'}
    assert (site / 'worksheet.html').read_bytes() == (meeting / 'worksheet.html').read_bytes()
    checksum = sha256((site / ARCHIVE).read_bytes()).hexdigest()
    assert (site / 'SHA256SUMS').read_bytes() == f'{checksum}  {ARCHIVE}\n'.encode()
    for folder in ('reports', 'evidence'):
        assert {p.name for p in (meeting / folder).iterdir()} == set(CASES)
    for family, cases in CASES.items():
        tool = TOOLS / f'pilot_{family}.py'
        evidence = meeting / 'evidence' / family
        run(delivery, 'verify-demo', evidence, tool=tool)
        run(delivery, 'preview', '--out', family, tool=tool)
        assert {p.name for p in evidence.iterdir()} == set(cases.split())
        for name in cases.split():
            report = json.loads((evidence / name / 'review/report.json').read_bytes())
            assert report['human_review_required'] and report['approval'] == 'not_assessed'
            expected = (delivery / family / f'{name}.html').read_bytes()
            assert f'href="reports/{family}/{name}.html"' in (site / 'index.html').read_text(encoding='utf-8')
            assert (site / 'reports' / family / f'{name}.html').read_bytes() == expected
            assert (meeting / 'reports' / family / f'{name}.html').read_bytes() == expected
    # Only inspect the locally built fixture. Neither verifier nor receiver needs a ZIP parser for supplied bytes.
    with ZipFile(site / ARCHIVE) as z:
        members = {'pilot-field-guide/' + p.relative_to(meeting).as_posix(): p.read_bytes()
                   for p in meeting.rglob('*') if p.is_file()}
        assert sorted(n for n in z.namelist() if not n.endswith('/')) == sorted(members)
        assert all(z.read(name) == raw for name, raw in members.items())


def test_printed_lessons_still_follow_from_received_evidence(delivery):
    def report(case):
        return json.loads((delivery / 'meeting/evidence' / case / 'review/report.json').read_bytes())

    partial, placement = (report('brief/' + name)['sensitivity'] for name in ('partial', 'placement'))
    assert partial['unknown'] == placement['unknown'] == 5
    assert partial['common_mix']['guaranteed_at'] == placement['common_mix']['possible_at'] == 4
    assert placement['common_mix']['guaranteed_at'] == 5

    reversal, loss = (report('strata/' + name)['analysis'] for name in ('reversal', 'hidden-loss'))
    assert reversal['overall']['contrast']['lower'] == {'numerator': 33, 'denominator': 100}
    assert reversal['standardized']['upper'] == {'numerator': -3, 'denominator': 40}
    assert loss['standardized']['direction'] == 'increase'
    complex_group = next(group for group in loss['groups'] if group['name'] == 'complex')
    assert complex_group['contrast']['upper'] == {'numerator': -1, 'denominator': 25}

    reopened, continuous = (report('time/' + name)['rows'][0] for name in ('reopened', 'continuous'))
    assert reopened['outcome'] == continuous['outcome'] == 'success'
    assert reopened['lower_s'] - continuous['upper_s'] == 26 * 86400
    surge, even = (report('pricing/' + name) for name in ('surge', 'even'))
    assert surge['baseline'] == even['baseline'] and surge['baseline']['cases'] == 300000
    assert [case['selected']['difference_usd'] for case in (surge, even)] == ['400.000000', '-600.000000']
    pressure, order = (report('capacity/' + name) for name in ('pressure', 'order'))
    assert pressure['native_counts']['known_deadline_failures'] == order['native_counts']['known_deadline_failures'] == 1
    assert pressure['diagnosis']['bottleneck']['shortfall_s'] == 3
    assert pressure['alternative']['schedule'] == order['alternative']['schedule']
    assert pressure['alternative']['missed_rows'] == [1] and not order['alternative']['missed_rows']

    matched, shifted, handoff, unknown, stopped = (report('access/' + name) for name in CASES['access'].split())
    assert [case['exit_code'] for case in (matched, shifted, handoff, unknown, stopped)] == [0, 1, 0, 1, 1]
    assert matched['native_report_sha256'] == shifted['native_report_sha256']
    for case, first in ((matched, 3), (shifted, 2)):
        assert case['overall']['planned'] == 4
        for arm, first_try in (('baseline', 3), ('candidate', first)):
            side = case['overall'][arm]
            assert (side['completed'], side['attempts'], side['contacts']) == (4, 6, 7)
            assert side['active_min_s'] == side['active_max_s'] == 380
            assert (side['first_completed'], side['retry_cases']) == (first_try, 4 - first_try)
    assisted = handoff['overall']['candidate']
    assert (assisted['contacts'], assisted['attempts'], assisted['assisted_attempts']) == (5, 4, 1)
    assert assisted['retry_cases'] == 0
    missing = unknown['overall']['candidate']
    assert (missing['unknown'], missing['no_start']) == (1, 0)
    assert (missing['first_completed'], missing['first_upper']) == (3, 4)
    abandoned = stopped['overall']['candidate']
    assert (abandoned['completed'], abandoned['no_start'], abandoned['unknown']) == (2, 1, 1)
    assert (abandoned['first_completed'], abandoned['first_upper']) == (2, 3)


def test_another_valid_attempt_history_for_identical_journeys_is_not_the_same_delivery(delivery, tmp_path):
    root = tmp_path.resolve()
    meeting = shutil.copytree(delivery / 'meeting', root / 'received')
    a, b = (meeting / 'evidence/access' / case for case in ('matched', 'retry-shift'))
    for source in ('plan.json', 'baseline.json', 'candidate.json'):
        assert (a / source).read_bytes() == (b / source).read_bytes()
    original = (a / 'attempts.json').read_bytes()
    replacement = (b / 'attempts.json').read_bytes()
    assert original != replacement
    (a / 'attempts.json').write_bytes(replacement)
    run(root, 'verify-folder', 'received', expect=2)
    assert (a / 'attempts.json').read_bytes() == replacement


def test_shared_guide_refuses_missing_or_swapped_links_before_build(delivery, tmp_path):
    root = tmp_path.resolve()
    args = ('build', '--shared-previews', '--out', 'pilot-guide')
    run(root, *args, expect=2)
    assert not (root / 'pilot-guide').exists()
    for family in CASES:
        shutil.copytree(delivery / 'meeting' / 'reports' / family, root / ('pilot-' + family))
    target = root / 'pilot-capacity/pressure.html'
    expected = target.read_bytes()
    target.write_bytes((root / 'pilot-capacity/order.html').read_bytes())
    run(root, *args, expect=2)
    assert not (root / 'pilot-guide').exists()
    target.write_bytes(expected)
    run(root, *args)
    assert not (root / 'pilot-guide/reports').exists()
    assert b'href="../pilot-capacity/pressure.html"' in (root / 'pilot-guide/index.html').read_bytes()
    assert (root / 'pilot-guide' / ARCHIVE).read_bytes() == (delivery / 'site' / ARCHIVE).read_bytes()


def test_stable_archive_and_distinct_revision_label(delivery, tmp_path):
    root, revision = tmp_path.resolve(), '1a' * 20
    run(root, 'build', '--out', 'site', '--source-commit', revision)
    assert revision.encode() in (root / 'site/index.html').read_bytes()
    assert (root / 'site' / ARCHIVE).read_bytes() == (delivery / 'site' / ARCHIVE).read_bytes()
    run(root, 'build', '--out', 'bad', '--source-commit', '<private-marker>', expect=2)
    assert not (root / 'bad').exists()


def test_rewritten_checksum_cannot_authorize_modified_zip(delivery, tmp_path):
    root = tmp_path.resolve()
    altered = bytearray((delivery / 'site' / ARCHIVE).read_bytes())
    altered[len(altered) // 2] ^= 1
    (root / ARCHIVE).write_bytes(altered)
    (root / 'SHA256SUMS').write_text(f'{sha256(altered).hexdigest()}  {ARCHIVE}\n')
    run(root, 'verify', ARCHIVE, expect=2)
    run(root, 'receive', ARCHIVE, '--out', 'bad', expect=2)
    assert not (root / 'bad').exists()
    run(root, 'receive', delivery / 'site' / ARCHIVE, '--out', root, expect=2)
    assert (root / ARCHIVE).read_bytes() == altered


@pytest.mark.parametrize('path', ['START_HERE.html', 'worksheet.html', 'reports/pricing/even.html',
                                  'evidence/capacity/order/proposal.json', 'evidence/brief/partial/review/review.html',
                                  'evidence/time/reopened/review/report.json', 'evidence/strata/gap/pins.json',
                                  'evidence/time/extra/private-marker.txt'])
def test_recheck_rejects_incomplete_changed_or_extra_content_without_repair(delivery, tmp_path, path):
    root = tmp_path.resolve()
    meeting = shutil.copytree(delivery / 'meeting', root / 'received')
    target = meeting / path
    if path == 'worksheet.html':
        target.unlink()
    else:
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(b'private-marker')
    run(root, 'verify-folder', 'received', expect=2)
    assert not target.exists() if path == 'worksheet.html' else target.read_bytes() == b'private-marker'


def test_identical_linked_evidence_directory_is_not_a_delivery(delivery, tmp_path):
    root = tmp_path.resolve()
    meeting = shutil.copytree(delivery / 'meeting', root / 'meeting')
    original = meeting / 'evidence/capacity'
    original.rename(root / 'saved')
    try:
        original.symlink_to(root / 'saved', target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('directory symlinks unavailable')
    run(root, 'verify-folder', 'meeting', expect=2)
