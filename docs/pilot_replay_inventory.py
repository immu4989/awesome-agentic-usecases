"""Package only the reviewed source needed to reproduce both public teaching archives.

The publication builder checks each member against its approved revision. This
encoder never imports the input tree or opens an evidence archive.
"""
from io import BytesIO
from pathlib import Path, PurePosixPath
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from pilot_starter_archive import MAX_TOTAL_BYTES, STAMP, _read


# Frozen after exercising both native receivers under -I -B -S, not just importing
# them: the workbook lessons and queue examples load additional modules at runtime.
# Review changes explicitly; a new file in a checkout must never opt itself in.
MEMBERS = (
    'LICENSE',
    'docs/OFFLINE_REPLAY.md',
    # pilot_capacity loads these two fixtures by filename, not by module import.
    'harness/examples/evaluation-review/review_queue.py',
    'harness/examples/evaluation-review/routing_workload.py',
    'harness/src/aau_harness/__init__.py',
    'harness/src/aau_harness/agent_bom.py',
    'harness/src/aau_harness/agent_loop.py',
    'harness/src/aau_harness/authority_html.py',
    'harness/src/aau_harness/burden_demo.py',
    'harness/src/aau_harness/burden_review.py',
    'harness/src/aau_harness/case_mix.py',
    'harness/src/aau_harness/case_mix_decomposition.py',
    'harness/src/aau_harness/case_mix_demo.py',
    'harness/src/aau_harness/contract_runtime.py',
    'harness/src/aau_harness/cost.py',
    'harness/src/aau_harness/coverage_review.py',
    'harness/src/aau_harness/decision_gate.py',
    'harness/src/aau_harness/delegation.py',
    'harness/src/aau_harness/eval_audit.py',
    'harness/src/aau_harness/eval_budget.py',
    'harness/src/aau_harness/eval_budget_gate.py',
    'harness/src/aau_harness/eval_compare.py',
    'harness/src/aau_harness/eval_csv.py',
    'harness/src/aau_harness/eval_csv_review.py',
    'harness/src/aau_harness/eval_diagnostics.py',
    'harness/src/aau_harness/eval_failure_bound.py',
    'harness/src/aau_harness/eval_failure_pack.py',
    'harness/src/aau_harness/eval_import.py',
    'harness/src/aau_harness/eval_operations.py',
    'harness/src/aau_harness/eval_otlp.py',
    'harness/src/aau_harness/eval_otlp_review.py',
    'harness/src/aau_harness/eval_pack.py',
    'harness/src/aau_harness/eval_policy.py',
    'harness/src/aau_harness/eval_repeatability.py',
    'harness/src/aau_harness/eval_retries.py',
    'harness/src/aau_harness/eval_retry_review.py',
    'harness/src/aau_harness/eval_routing.py',
    'harness/src/aau_harness/eval_service_contract_diff.py',
    'harness/src/aau_harness/eval_service_review.py',
    'harness/src/aau_harness/eval_service_traces.py',
    'harness/src/aau_harness/evaluation_context.py',
    'harness/src/aau_harness/evaluator_workbook.py',
    'harness/src/aau_harness/evidence_bag.py',
    'harness/src/aau_harness/exposure_review.py',
    'harness/src/aau_harness/grader_demo.py',
    'harness/src/aau_harness/grader_exposure.py',
    'harness/src/aau_harness/grader_exposure_demo.py',
    'harness/src/aau_harness/grader_pack.py',
    'harness/src/aau_harness/grader_review.py',
    'harness/src/aau_harness/grader_sensitivity.py',
    'harness/src/aau_harness/inspect_pack.py',
    'harness/src/aau_harness/intake_review.py',
    'harness/src/aau_harness/lifecycle_cost.py',
    'harness/src/aau_harness/lifecycle_demo.py',
    'harness/src/aau_harness/outcome_demo.py',
    'harness/src/aau_harness/outcome_monitor.py',
    'harness/src/aau_harness/outcome_revision.py',
    'harness/src/aau_harness/outcome_revision_demo.py',
    'harness/src/aau_harness/pilot_flow.py',
    'harness/src/aau_harness/pilot_flow_analysis.py',
    'harness/src/aau_harness/pilot_window.py',
    'harness/src/aau_harness/pilot_window_analysis.py',
    'harness/src/aau_harness/pilot_window_demo.py',
    'harness/src/aau_harness/public_value.py',
    'harness/src/aau_harness/public_value_review.py',
    'harness/src/aau_harness/queue_pack.py',
    'harness/src/aau_harness/reference_review.py',
    'harness/src/aau_harness/referral_review.py',
    'harness/src/aau_harness/report.py',
    'harness/src/aau_harness/report_html.py',
    'harness/src/aau_harness/reporting.py',
    'harness/src/aau_harness/review_queue.py',
    'harness/src/aau_harness/runner.py',
    'harness/src/aau_harness/service_challenge.py',
    'harness/src/aau_harness/service_reproducer.py',
    'harness/src/aau_harness/workbook_archive.py',
    'harness/src/aau_harness/workbook_html.py',
    'harness/tools/pilot_access.py',
    'harness/tools/pilot_access_html.py',
    'harness/tools/pilot_access_inputs.py',
    'harness/tools/pilot_brief.py',
    'harness/tools/pilot_brief_demo.py',
    'harness/tools/pilot_brief_html.py',
    'harness/tools/pilot_brief_sensitivity.py',
    'harness/tools/pilot_capacity.py',
    'harness/tools/pilot_capacity_html.py',
    'harness/tools/pilot_capacity_math.py',
    'harness/tools/pilot_field_guide.py',
    'harness/tools/pilot_field_guide_html.py',
    'harness/tools/pilot_pricing.py',
    'harness/tools/pilot_pricing_html.py',
    'harness/tools/pilot_pricing_math.py',
    'harness/tools/pilot_review_cli.py',
    'harness/tools/pilot_strata.py',
    'harness/tools/pilot_strata_demo.py',
    'harness/tools/pilot_strata_html.py',
    'harness/tools/pilot_strata_math.py',
    'harness/tools/pilot_time.py',
    'harness/tools/pilot_time_demo.py',
    'harness/tools/pilot_time_html.py',
    'harness/tools/pilot_time_math.py',
    'harness/tools/receive_workbook.py',
    'harness/tools/replay_pilot_pair.py',
)
PREFIX = 'pilot-replay/'


def _require(condition):
    if not condition:
        raise ValueError('pilot_replay_archive_rejected')


def archive_bytes(root: Path) -> bytes:
    """Preserve source bytes; discard filesystem metadata and executable permissions."""
    root = Path(root).absolute()
    entries = {PREFIX: b''}
    total = 0
    for name in MEMBERS:
        relative = PurePosixPath(name)
        _require(not relative.is_absolute() and relative.as_posix() == name and '..' not in relative.parts
                 and ':' not in name and '\\' not in name and PREFIX + name not in entries)
        path = root / name
        _require(path.lstat().st_nlink == 1)
        data = _read(path)  # Bounded regular file; reject linked ancestors or changes during capture.
        total += len(data)
        _require(total <= MAX_TOTAL_BYTES)
        entries[PREFIX + name] = data
        for parent in relative.parents:
            if parent.parts:
                entries[PREFIX + parent.as_posix() + '/'] = b''

    output = BytesIO()
    with ZipFile(output, 'w', compression=ZIP_STORED, allowZip64=False) as archive:
        for name, data in sorted(entries.items()):
            info = ZipInfo(name, date_time=STAMP)
            info.create_system = 3
            info.create_version = info.extract_version = 20
            info.external_attr = (0o40755 << 16) | 0x10 if name.endswith('/') else 0o100644 << 16
            archive.writestr(info, data)
    raw = output.getvalue()
    _require(len(raw) <= MAX_TOTAL_BYTES)
    with ZipFile(BytesIO(raw)) as archive:
        _require(archive.namelist() == sorted(entries))
        for name, data in entries.items():
            _require(archive.read(name) == data)
    return raw
