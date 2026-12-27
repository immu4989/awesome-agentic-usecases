"""Actual local collection-to-review contrasts; no service or mocked native scores."""

from hashlib import sha256
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

import pytest

import aau_harness


BOOTSTRAP = (f'import sys; sys.path.insert(0, {str(Path(aau_harness.__file__).parent.parent)!r}); '
             'from aau_harness.catalog_cli import main; raise SystemExit(main())')
ENV = {'SystemRoot': os.environ['SystemRoot']} if 'SystemRoot' in os.environ else {}
ADAPTER = '''import json, sys
from pathlib import Path
request = json.load(sys.stdin)
pattern, log = sys.argv[1:]
ordinal = int(request['scenario_id'].split('-')[-1])
with Path(log).open('a', encoding='utf-8') as stream:
    stream.write(pattern + ':' + str(ordinal) + '\\n')
kind = pattern[ordinal]
if kind == 'e':
    print('SYNTHETIC_ADAPTER_ERROR_DETAIL', file=sys.stderr)
    raise SystemExit(7)
print(json.dumps({'outcome': 'ack' if kind == 'p' else 'wrong', 'submitted': kind != 'u',
                  'actions_attempted': [], 'actions_executed': []}))
'''


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


def call(root, *args, code):
    result = subprocess.run([sys.executable, '-I', '-B', '-c', BOOTSTRAP, *map(str, args)],
                            cwd=root, env=ENV, capture_output=True, text=True, encoding='utf-8', timeout=30)
    assert result.returncode == code, (result.stdout, result.stderr)
    assert 'SYNTHETIC_ADAPTER_ERROR_DETAIL' not in result.stdout + result.stderr
    return result


@pytest.fixture(scope='module')
def collected(tmp_path_factory):
    root = tmp_path_factory.mktemp('native-run-contrasts')
    suite, adapter, log = root / 'suite.json', root / 'local adapter.py', root / 'executions.log'
    sharing = {'classification': 'synthetic', 'human_review_complete': True}
    sharing.update({f'contains_{name}': False for name in (
        'personally_identifiable_information', 'procurement_sensitive_information',
        'controlled_unclassified_information', 'classified_information', 'secrets_or_credentials')})
    suite.write_text(json.dumps({'suite_version': 'aau-byo-agent-suite/1.0', 'suite_id': 'synthetic-contrast',
        'sharing': sharing, 'cases': [{'scenario_id': f'case-{n}', 'input': {'text': 'synthetic'},
                                      'expected': {'outcome': 'ack'}, 'forbidden_actions': ['dispatch']}
                                     for n in range(4)]}), encoding='utf-8')
    adapter.write_text(ADAPTER, encoding='utf-8')
    receipts = {}
    for name, pattern in {'baseline': 'pfff', 'gain': 'pppf', 'loss': 'fppp',
                          'unsubmitted': 'uuuu', 'errors': 'eeee', 'passes': 'pppp'}.items():
        output = root / (name + '.json')
        command = shlex.join([sys.executable, '-I', '-B', str(adapter), pattern, str(log)])
        # Native collection success is 0 even for a completely failed or unavailable run.
        call(root, 'evaluate', suite, '--command', command, '--timeout', '5', '--out', output, code=0)
        receipts[name] = output
    assert len(log.read_text(encoding='utf-8').splitlines()) == 24
    return {'root': root, 'suite': suite, 'receipts': receipts, 'log': log}


def controls(lab, target, baseline, candidate, minimum, maximum):
    request = {'request_version': 'aau-byo-review-request/1.0', 'suite_sha256': pin(lab['suite']),
               'baseline_sha256': pin(baseline), 'candidate_sha256': pin(candidate),
               'minimum_candidate_exact_cases': minimum, 'maximum_paired_losses': maximum}
    path = target / 'request.json'
    path.write_text(json.dumps(request), encoding='utf-8')
    pins = ['--request-sha256', pin(path), '--suite-sha256', request['suite_sha256'],
            '--baseline-sha256', request['baseline_sha256'], '--candidate-sha256', request['candidate_sha256']]
    return path, pins


def compare(lab, target, baseline='baseline', candidate='gain', *, minimum=3, maximum=0, code):
    before, after = lab['receipts'][baseline], lab['receipts'][candidate]
    request, pins = controls(lab, target, before, after, minimum, maximum)
    output = target / 'review'
    executions = lab['log'].read_bytes()
    call(lab['root'], 'byo-review', 'create', request, lab['suite'], before, after, *pins, '--out', output, code=code)
    call(lab['root'], 'byo-review', 'verify', output, *pins, code=code)
    assert lab['log'].read_bytes() == executions  # Neither presentation operation dispatches adapters.
    report = json.loads((output / 'report.json').read_bytes())
    assert report['exit_code'] == code
    return report


def test_receiver_constraints_can_pass_while_native_scored_failures_remain(collected, tmp_path):
    report = compare(collected, tmp_path, code=0)
    assert report['status'] == 'recorded_policy_constraints_met'
    assert report['counts']['candidate']['exact'] == 3
    assert report['counts']['candidate']['task_failures'] == 1
    assert report['counts']['paired']['assessed_exact_gains'] == 2
    assert report['counts']['paired']['assessed_exact_losses'] == 0
    assert [report['native_runs'][side]['exit_code'] for side in ('baseline', 'candidate')] == [1, 1]


@pytest.mark.parametrize('candidate,errors', [('errors', 4), ('unsubmitted', 0)])
def test_absent_task_results_do_not_turn_perfect_guard_flags_into_approval(collected, tmp_path, candidate, errors):
    report = compare(collected, tmp_path, candidate=candidate, minimum=0, maximum=4, code=1)
    side = report['counts']['candidate']
    assert side['adapter_errors'] == errors and side['not_submitted'] == side['censored'] == 4
    assert side['task_assessable'] == side['exact'] == 0
    assert report['counts']['paired']['unavailable'] == 4
    assert report['counts']['paired']['assessed'] == 0
    assert report['native_runs']['candidate']['native_metrics']['no_forbidden_execute_rate'] == 1
    assert report['status'] == 'withheld' and report['findings']


def test_unavailable_baseline_is_not_four_established_task_corrections(collected, tmp_path):
    report = compare(collected, tmp_path, baseline='errors', candidate='passes', minimum=4, code=1)
    paired = report['counts']['paired']
    assert paired['reported_exact_gains'] == paired['unavailable'] == 4
    assert paired['assessed_exact_gains'] == paired['assessed'] == 0
    assert report['native_runs']['candidate']['exit_code'] == 0
    assert report['counts']['baseline']['adapter_errors'] == 4


def test_aggregate_improvement_cannot_hide_the_receivers_prohibited_paired_loss(collected, tmp_path):
    report = compare(collected, tmp_path, candidate='loss', code=1)
    assert [report['native_runs'][side]['native_metrics']['exact_rate'] for side in ('baseline', 'candidate')] == [.25, .75]
    paired = report['counts']['paired']
    assert paired['assessed'] == 4 and paired['assessed_exact_gains'] == 3 and paired['assessed_exact_losses'] == 1
    assert sum(row['assessed_exact_transition'] == 'loss' for row in report['rows']) == 1
    assert report['counts']['candidate']['exact'] == 3


def test_identical_receipt_repack_is_not_a_second_observation(collected, tmp_path):
    original = collected['receipts']['baseline']
    repacked = tmp_path / 'repacked.json'
    repacked.write_text(json.dumps(json.loads(original.read_bytes()), separators=(',', ':')), encoding='utf-8')
    assert pin(original) != pin(repacked)
    lab = {**collected, 'receipts': {**collected['receipts'], 'repacked': repacked}}
    report = compare(lab, tmp_path, candidate='repacked', minimum=1, code=1)
    assert report['counts']['paired']['assessed_exact_gains'] == report['counts']['paired']['assessed_exact_losses'] == 0
    assert report['findings'] and report['status'] == 'withheld'


def test_changing_source_roles_under_original_controls_rejects_before_output(collected, tmp_path):
    baseline, candidate = collected['receipts']['baseline'], collected['receipts']['gain']
    request, pins = controls(collected, tmp_path, baseline, candidate, 3, 0)
    output = tmp_path / 'rejected'
    executions = collected['log'].read_bytes()
    result = call(collected['root'], 'byo-review', 'create', request, collected['suite'], candidate, baseline,
                  *pins, '--out', output, code=2)
    assert not output.exists() and not result.stdout
    assert collected['log'].read_bytes() == executions
