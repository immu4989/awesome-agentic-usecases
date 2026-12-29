#!/usr/bin/env python3
"""Test a trusted local wheel outside the checkout in a fresh, no-index Python 3.11+ venv."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import sys
import tempfile
import venv
from xml.etree import ElementTree as ET


def smoke(wheel: Path, *, workbook_archive=None, workbook_sha256=None) -> None:
    if (workbook_archive is None) != (workbook_sha256 is None):
        raise ValueError('supply the workbook archive and independent reference digest together')
    if sys.version_info < (3, 11):
        raise ValueError("this no-dependency wheel smoke requires Python 3.11+; it is not the minimum-version test")
    wheel = wheel.resolve(strict=True)
    if not wheel.is_file() or not wheel.name.startswith("aau_harness-") or wheel.suffix != ".whl":
        raise ValueError("provide one locally built aau_harness wheel")
    print(f"Installed core probe: Python {platform.python_version()}, {platform.system()}, {platform.machine()}.", flush=True)
    commands_exercised = 0
    with tempfile.TemporaryDirectory(prefix="aau-installed-wheel-") as temporary:
        root = Path(temporary)
        environment = root / "venv"
        venv.EnvBuilder(with_pip=True).create(environment)
        binary = environment / ("Scripts" if os.name == "nt" else "bin")
        python = binary / ("python.exe" if os.name == "nt" else "python")
        cli = binary / ("aau.exe" if os.name == "nt" else "aau")
        env = {key: value for key, value in os.environ.items() if key not in ("PYTHONPATH", "PYTHONHOME")}
        env["PYTHONNOUSERSITE"] = "1"

        def run(args, expected=0):
            nonlocal commands_exercised
            result = subprocess.run([str(value) for value in args], cwd=root, env=env,
                                    capture_output=True, text=True, timeout=60)
            if result.returncode != expected:
                raise RuntimeError(f"installed-wheel command returned {result.returncode}, expected {expected}: "
                                   + result.stdout + result.stderr)
            commands_exercised += 1
            return result.stdout

        def inspect_recorded(profile, packet, expected, *, source=None):
            # Fixed synthetic controls are captured independently of the supplied manifest/report.
            plan_pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
            source_args = ([] if source is None else
                           ['--source-sha256', hashlib.sha256((packet / source).read_bytes()).hexdigest()])
            base = [cli, 'inspect-pack', packet, '--expect', profile]
            command = [*base, '--plan-sha256', plan_pin, *source_args]
            guide = json.loads(run([cli, 'intake-guide', profile, '--json']))
            sheet = guide['profiles'][0]
            substitutions = {'aau': str(cli), 'PATH_TO_PACK': str(packet), 'EXPECTED_PLAN_SHA256': plan_pin,
                             'EXPECTED_SOURCE_SHA256': source_args[-1] if source_args else ''}
            generated = [substitutions.get(arg, arg) for arg in sheet['verification_argv']]
            if (guide['guide_version'] != 'aau-intake-guide/1.0' or guide['profile_count'] != 1
                    or len(guide['profiles']) != 1 or guide['verification_status'] != 'not_performed'
                    or sheet['profile'] != profile or sheet['source_member'] != source
                    or sheet['plan_required'] is not True or sheet['budget_supported'] is not False
                    or sheet['optional_parser_required'] is not False or generated != list(map(str, command))):
                raise RuntimeError('installed intake guide changed required controls or claimed verification')
            inspected = json.loads(run(command, expected=expected))
            native = json.loads((packet / 'report.json').read_bytes())
            assessment = inspected['assessment']
            version = '1.1' if profile == 'scrt-retest' else '1.2'
            status = native['status']
            if profile == 'scrt-retest' and status == 'no_retest_gaps':
                status = 'no_diagnostic_tripwires'
            if (inspected['inspection_version'] != 'aau-recorded-pack-inspection/' + version
                    or inspected['profile'] != profile or inspected['verification_status'] != 'verified'
                    or inspected['exit_code'] != native['exit_code'] or native['exit_code'] != expected
                    or assessment['status'] != status
                    or any(assessment.get(key) != value for key, value in native.items() if value == 'not_assessed')):
                raise RuntimeError('installed inspection lost its native outcome or promoted a non-decision')
            if not expected:
                return
            saved = root / f'{profile}-inspection.json'
            run([*command, '--out', saved], expected=expected)
            if json.loads(saved.read_bytes()) != inspected:
                raise RuntimeError('saved recorded inspection differs from its direct result')
            run([*command, '--verify', saved], expected=expected)
            run([*base, *source_args], expected=2)
            run([*base, '--plan-sha256', '0' * 64, *source_args], expected=2)
            if source is not None:
                run([*base, '--plan-sha256', plan_pin], expected=2)
                run([*base, '--plan-sha256', plan_pin, '--source-sha256', '0' * 64], expected=2)
            else:
                run([*command, '--source-sha256', '0' * 64], expected=2)
            inspected['exit_code'] = 0
            saved.write_text(json.dumps(inspected, indent=2) + '\n', encoding='utf-8')
            run([*command, '--verify', saved], expected=2)

        def receive_bag(command, profile, native_exit, expected):
            receipt = json.loads(run(command, expected=expected))
            if (receipt['report_version'] != 'aau-bag-receipt/1.0'
                    or receipt['transport_status'] != 'transport_fixity_verified'
                    or receipt['profile'] != profile or receipt['native_exit_code'] != native_exit
                    or receipt['exit_code'] != expected or receipt['human_review_required'] is not True
                    or receipt['decision_status'] != 'not_assessed'):
                raise RuntimeError('installed bag receipt lost native outcomes or invented approval')
            return receipt

        run([python, "-I", "-m", "pip", "--isolated", "install", "--no-index", "--no-deps", "--disable-pip-version-check", wheel])
        location = Path(run([python, "-I", "-c", "import aau_harness; print(aau_harness.__file__)"]).strip()).resolve()
        if environment.resolve() not in location.parents:
            raise RuntimeError("import resolved outside the isolated installation")
        run([cli, "runtime-info", "--out", "runtime.json"])
        run([cli, "runtime-info", "--verify", "runtime.json"])
        # A successful collection isn't a passing evaluation. Exercise an actual
        # local command from the installed starter, then a bad response and an error.
        run([cli, 'init', 'run-example'])
        suite = root / 'run-example/suite.json'
        suite_pin = hashlib.sha256(suite.read_bytes()).hexdigest()
        mixed = root / 'mixed-adapter.py'
        mixed.write_text(
            "import json, sys\n"
            "case = json.load(sys.stdin)['scenario_id']\n"
            "if case == 'route-003': sys.exit(7)\n"
            "print(json.dumps({'outcome': 'route_official_source'}))\n", encoding='utf-8')
        for name, adapter, expected in [('passed-run', root / 'run-example/adapter_command.py', 0),
                                        ('mixed-run', mixed, 1)]:
            receipt = root / (name + '.json')
            output = root / name
            command = shlex.join([str(python), '-I', '-B', str(adapter)])
            run([cli, 'evaluate', suite, '--command', command, '--out', receipt])
            review = [cli, 'review-ci', 'run', suite, receipt, '--suite-sha256', suite_pin,
                      '--receipt-sha256', hashlib.sha256(receipt.read_bytes()).hexdigest()]
            run([*review, '--out', output], expected=expected)
            run([*review, '--verify', output], expected=expected)
            tree = ET.fromstring((output / 'junit.xml').read_bytes())
            cases = tree.findall('.//testcase')
            if (len(cases) != 3 or len({row.attrib['name'] for row in cases}) != 3
                    or len(tree.findall('.//failure')) != expected
                    or len(tree.findall('.//error')) != expected or tree.findall('.//skipped')):
                raise RuntimeError('native run CI did not retain the exact command results')
            (output / 'junit.xml').write_bytes(b'<testsuites/>')
            run([*review, '--verify', output], expected=2)
        run([cli, 'workflows', 'demo', 'byo-review', '--out', 'pair-guide'])
        paired_root = root / 'pair-guide/example'
        for contrast in ('complete', 'recorded-gain', 'aggregate-gain-with-loss', 'adapter-errors',
                         'baseline-unavailable', 'newly-denied', 'forbidden-action', 'reused-receipt'):
            pack = paired_root / contrast
            expected = int(contrast not in ('complete', 'recorded-gain'))
            sources = [pack / (name + '.json') for name in ('request', 'suite', 'baseline', 'candidate')]
            pins = [arg for path in sources for arg in (
                '--' + path.stem + '-sha256', hashlib.sha256(path.read_bytes()).hexdigest())]
            run([cli, 'byo-review', 'verify', pack, *pins], expected=expected)
            report = json.loads((pack / 'report.json').read_bytes())
            paired = report['counts']['paired']
            if report['exit_code'] != expected or len(report['rows']) != 4:
                raise RuntimeError('paired receipt comparison lost a case or changed the receiving status')
            if contrast == 'aggregate-gain-with-loss':
                if (paired['assessed_exact_gains'], paired['assessed_exact_losses']) != (3, 1):
                    raise RuntimeError('net score improvement hid a paired loss')
                rebuilt = root / 'native-receipt-replay'
                run([cli, 'byo-review', 'create', *sources, *pins, '--out', rebuilt], expected=1)
                run([cli, 'byo-review', 'verify', rebuilt, *pins[:-1], '0' * 64], expected=2)
                if (rebuilt / 'manifest.json').read_bytes() != (pack / 'manifest.json').read_bytes():
                    raise RuntimeError('installed comparison did not reproduce the receiving pack')
            if contrast == 'baseline-unavailable' and (paired['unavailable'], paired['assessed_exact_gains']) != (4, 0):
                raise RuntimeError('missing baseline responses were presented as established corrections')
        guide = json.loads(run([cli, 'intake-guide', '--json']))
        profiles = {row['profile'] for row in guide['profiles']}
        if (guide['guide_version'] != 'aau-intake-guide/1.0'
                or guide['verification_status'] != 'not_performed'
                or guide['profile_count'] != len(guide['profiles']) or len(profiles) != guide['profile_count']
                or not {'sarif-review', 'openvex-review', 'sbom-review', 'referral-review',
                        'burden-review', 'exit-rehearsal'} <= profiles):
            raise RuntimeError('installed intake guide lost profiles or claimed verification')
        run([cli, 'intake-guide', 'sarif-review', '--require-budget', '--json'], expected=2)
        run([cli, "artifact-review", "--help"])
        run([cli, "artifact-review", "demo", "--out", "requires-explicit-verifier"], expected=2)
        if (root / "requires-explicit-verifier").exists():
            raise RuntimeError("optional native artifact review wrote output without an explicit verifier")
        run([cli, "exit-rehearsal", "demo", "--out", "exit-learning"])
        for name in ('clean', 'drop-case', 'changed-deadline', 'changed-review', 'reordered-events',
                     'lost-receipt', 'partial-restore', 'lying-success', 'readable-unusable',
                     'duplicate-effect', 'workflow-no-op', 'unknown-budget'):
            packet = root / 'exit-learning' / name
            pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
            expected = 0 if name == 'clean' else 1
            run([cli, 'exit-rehearsal', 'verify', packet, '--plan-sha256', pin], expected=expected)
            if name in ('clean', 'workflow-no-op'):
                inspect_recorded('exit-rehearsal', packet, expected)
        packet = root / 'exit-learning' / 'clean'
        pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
        run([cli, 'exit-rehearsal', 'verify', packet, '--plan-sha256', '0' * 64], expected=2)
        run([cli, 'exit-rehearsal', 'rerun', packet, '--plan-sha256', pin, '--out', 'exit-rerun'])
        run([cli, 'exit-rehearsal', 'verify', 'exit-rerun', '--plan-sha256', pin])
        run([cli, 'exit-rehearsal', 'run', packet / 'plan.json', packet / 'scenario.json',
             '--plan-sha256', pin, '--out', 'exit-explicit'])
        run([cli, 'exit-rehearsal', 'demo', '--out', 'exit-learning'], expected=2)
        (packet / 'report.json').write_bytes((packet / 'report.json').read_bytes() + b' ')
        run([cli, 'exit-rehearsal', 'verify', packet, '--plan-sha256', pin], expected=2)
        run([cli, 'inspect-pack', packet, '--expect', 'exit-rehearsal', '--plan-sha256', pin], expected=2)
        identity = json.loads((root / "runtime.json").read_text())
        if "runtime_info.py" not in identity["source_files"] or str(root) in json.dumps(identity):
            raise RuntimeError("installed source receipt is incomplete or exposes local paths")
        run([cli, "self-check", "run", "--out", "self-check"])
        run([cli, "self-check", "verify", "self-check"])
        run([cli, "self-check", "run", "--out", "self-check"], expected=2)
        check_path = root / "self-check/checks.json"
        checks = json.loads(check_path.read_bytes())
        if (len(checks["checks"]) != 9 or any(c["status"] != "matched_expected" for c in checks["checks"])
                or str(root) in json.dumps(checks)):
            raise RuntimeError("installed self-check lost a fixed expectation or exposed the installation path")
        check_path.write_bytes(check_path.read_bytes() + b" ")
        run([cli, "self-check", "verify", "self-check"], expected=2)
        run([cli, "grader-pack", "demo", "--out", "grader-handoff"])
        workflows = json.loads(run([cli, "workflows", "list", "--json"]))
        if not workflows['workflows'] or not any(w['id'] == 'accessibility' and not w['installed_demo_available'] for w in workflows['workflows']):
            raise RuntimeError('installed workflow guide lost its checkout-only boundary')
        found = json.loads(run([cli, "workflows", "find", "cost", "--json"]))
        if [w['id'] for w in found['workflows']] != ['lifecycle-costs']:
            raise RuntimeError('installed workflow discovery did not find costs')
        run([cli, "workflows", "demo", "scan-change", "--out", "workflow-learning"])
        run([cli, "workflows", "demo", "scan-change", "--out", "workflow-learning"], expected=2)
        run([cli, "workflows", "demo", "accessibility", "--out", "must-not-create"], expected=2)
        if (root / 'must-not-create').exists():
            raise RuntimeError('checkout-only workflow wrote files')
        run([cli, 'workflows', 'workbook', '--profile', 'evaluator-start', '--out', 'evaluator-workbook'])
        workbook_root = root / 'evaluator-workbook'
        run([cli, 'workflows', 'verify-workbook', workbook_root])
        if workbook_archive is not None:
            # A local round trip alone would miss a platform-specific source or ZIP byte change.
            if (workbook_archive.is_symlink() or not workbook_archive.is_file()
                    or not 0 < workbook_archive.stat().st_size <= 64_000_000):
                raise ValueError('expected a bounded regular synthetic workbook ZIP')
            raw = workbook_archive.read_bytes()
            if hashlib.sha256(raw).hexdigest() != workbook_sha256:
                raise RuntimeError('generated ZIP differs from the reviewed cross-platform reference')
            received = root / 'evaluator-start.zip'
            received.write_bytes(raw)
            command = [cli, 'workflows', 'verify-workbook-archive', received]
            result = run(command)
            if '18 synthetic examples' not in result or '15 with review flags' not in result:
                raise RuntimeError('installed pre-extraction review lost the adverse example count')
            receipt_stdout = run([*command, '--json'])
            receipt = json.loads(receipt_stdout)
            if (receipt['archive_sha256'] != hashlib.sha256(raw).hexdigest()
                    or receipt['archive_bytes'] != len(raw) or receipt['profile'] != 'evaluator-start'
                    or receipt['native_exit_counts'] != {'0': 3, '1': 15}
                    or receipt['evidence_acceptance'] != 'not_assessed'
                    or receipt['publisher_authentication'] != 'not_assessed'
                    or received.name in receipt_stdout or str(received) in receipt_stdout):
                raise RuntimeError('installed archive JSON receipt lost byte binding or non-acceptance boundaries')
            if received.read_bytes() != raw or (root / 'evaluator-start').exists():
                raise RuntimeError('archive verification modified or extracted the download')
            received.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
            run(command, expected=2)
        run([cli, 'workflows', 'workbook', '--profile', 'evaluator-start', '--out', workbook_root], expected=2)
        workbook = json.loads((workbook_root / 'workbook.json').read_bytes())
        families = ['outcome-revision', 'grader-exposure', 'case-mix']
        if (workbook['profile'] != 'evaluator-start' or workbook['evidence_acceptance'] != 'not_assessed'
                or [lesson['id'] for lesson in workbook['lessons']] != families
                or {p.name for p in workbook_root.iterdir()} != {'index.html', 'workbook.json', 'manifest.json', *families}):
            raise RuntimeError('installed workbook changed its ordered lessons, inventory or non-acceptance boundary')
        workbook_examples = []
        controls = {'outcome-revision': 'reordered', 'grader-exposure': 'complete-separated', 'case-mix': 'stable-mix'}
        for lesson in workbook['lessons']:
            family = lesson['id']
            examples = lesson['examples']
            if (len(examples) != 6 or len({e['variant'] for e in examples}) != 6
                    or not all(isinstance(lesson[key], str) and lesson[key].strip()
                               for key in ('question', 'observation', 'caution'))):
                raise RuntimeError('installed workbook lost a complete six-variant lesson or its interpretation guide')
            for example in examples:
                relative = f"{family}/{example['variant']}"
                native = json.loads((workbook_root / relative / 'report.json').read_bytes())
                if (example['exit_code'] != int(example['variant'] != controls[family])
                        or native['exit_code'] != example['exit_code']
                        or example['report_path'] != relative + '/review.html'
                        or not (workbook_root / relative / 'review.html').is_file()
                        or not example['command'].startswith(f'aau {family} verify {relative} ')
                        or not example['description'].strip()):
                    raise RuntimeError('installed workbook hid a native finding or changed a relative replay recipe')
                workbook_examples.append(example)
        if (sum(e['exit_code'] == 0 for e in workbook_examples), sum(e['exit_code'] == 1 for e in workbook_examples)) != (3, 15):
            raise RuntimeError('installed workbook turned adverse examples into successful evidence')
        packet = workbook_root / 'case-mix/reversal'
        pin = hashlib.sha256((packet / 'request.json').read_bytes()).hexdigest()
        adverse = next(e for e in workbook['lessons'][2]['examples'] if e['variant'] == 'reversal')
        if adverse['command'] != f'aau case-mix verify case-mix/reversal --request-sha256 {pin}':
            raise RuntimeError('installed workbook case-mix command is not bound to the independently read request')
        # Execute only our fixed native command, never command text read from a workbook.
        run([cli, 'case-mix', 'verify', packet, '--request-sha256', pin], expected=1)
        with (workbook_root / 'index.html').open('ab') as stream:
            stream.write(b' ')
        run([cli, 'workflows', 'verify-workbook', workbook_root], expected=2)
        run([cli, 'workflows', 'demo', 'referral-closure', '--out', 'referral-learning'])
        for name in ('complete', 'missing-referral', 'decision-only', 'late-completion',
                     'duplicate-event', 'corrected-after-failure', 'abandoned', 'orphan-event'):
            packet = root / 'referral-learning/example' / name
            pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
            expected = int(name != 'complete')
            run([cli, 'referral-review', 'verify', packet, '--plan-sha256', pin], expected=expected)
            if name in ('complete', 'corrected-after-failure'):
                inspect_recorded('referral-review', packet, expected)
            report = json.loads((packet / 'report.json').read_bytes())
            if (report['exit_code'] != expected or report['counts']['expected'] != 8
                    or report['routing_review']['observation_count'] != 10
                    or report['human_correctness'] != 'not_assessed' or report['approval'] != 'not_assessed'):
                raise RuntimeError('installed referral review lost its census or invented outcome approval')
            if name == 'decision-only':
                row = next(row for row in report['rows'] if (row['scenario_id'], row['repeat']) == ('required-review', 0))
                if (row['state'] != 'unresolved' or row['wait_s'] != 4 or row['completion_s'] is not None
                        or report['counts']['completed'] != 7 or report['timing']['wait_s']['count'] != 8
                        or report['timing']['completion_s']['count'] != 7):
                    raise RuntimeError('installed referral review confused a decision with completed service')
            if name == 'corrected-after-failure':
                row = next(row for row in report['rows'] if (row['scenario_id'], row['repeat']) == ('required-review', 1))
                if (row['state'] != 'completed' or row['decision'] != 'corrected'
                        or not row['original_joint_failure'] or report['counts']['original_joint_failures'] != 1
                        or report['routing_review']['recorded_joint_failures'] != 1
                        or not any(f['code'] == 'original_joint_failure' for f in report['findings'])):
                    raise RuntimeError('installed referral correction erased an original failure')
        packet = root / 'referral-learning/example/complete'
        pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
        create_referral = [cli, 'referral-review', 'create', packet / 'plan.json', packet / 'routing-plan.json',
                           packet / 'evaluation.json', packet / 'events.json']
        run([*create_referral, '--plan-sha256', pin, '--out', 'referral-copy'])
        run([cli, 'referral-review', 'verify', 'referral-copy', '--plan-sha256', pin])
        run([*create_referral, '--plan-sha256', pin, '--out', 'referral-copy'], expected=2)
        run([cli, 'workflows', 'demo', 'referral-closure', '--out', 'referral-learning'], expected=2)
        run([cli, 'referral-review', 'verify', packet, '--plan-sha256', '0' * 64], expected=2)
        run([*create_referral, '--plan-sha256', '0' * 64, '--out', 'invalid-referral'], expected=2)
        if (root / 'invalid-referral').exists():
            raise RuntimeError('installed referral review wrote a packet for an incorrect plan pin')
        report_path = packet / 'report.json'
        report_path.write_bytes(report_path.read_bytes() + b' ')
        manifest_path = packet / 'manifest.json'
        manifest = json.loads(manifest_path.read_bytes())
        manifest['files_sha256']['report.json'] = hashlib.sha256(report_path.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n', encoding='utf-8')
        run([cli, 'referral-review', 'verify', packet, '--plan-sha256', pin], expected=2)
        run([cli, 'inspect-pack', packet, '--expect', 'referral-review', '--plan-sha256', pin], expected=2)
        run([cli, 'workflows', 'demo', 'service-burden', '--out', 'burden-learning'])
        burden_fields = ('completed', 'abandoned', 'missing', 'active_min_s', 'active_max_s',
                         'completed_elapsed_sum_s', 'outlay_observed_count', 'outlay_observed_cents')
        burden_expected = {
            'complete': (4, 0, 0, 380, 380, 840, 4, 0, 0, 0),
            'faster-more-work': (4, 0, 0, 410, 410, 820, 4, 0, 30, 30),
            'survivor-bias': (2, 1, 1, 150, 750, 160, 3, 0, -230, 370),
            'channel-handoff': (4, 0, 0, 380, 380, 840, 4, 500, 0, 0),
            'unknown-effort': (4, 0, 0, 360, 380, 840, 2, 0, -20, 0),
        }
        for name, wanted in burden_expected.items():
            packet = root / 'burden-learning/example' / name
            # These are fixed synthetic demo controls, never pins taken from a supplied manifest.
            pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
            expected = int(name != 'complete')
            run([cli, 'burden-review', 'verify', packet, '--plan-sha256', pin], expected=expected)
            if name in ('complete', 'survivor-bias'):
                inspect_recorded('burden-review', packet, expected)
            report = json.loads((packet / 'report.json').read_bytes())
            overall = report['scopes'][0]
            paired = overall['paired']
            actual = tuple(overall['candidate'][field] for field in burden_fields)
            actual += (paired['active_delta_min_s'], paired['active_delta_max_s'])
            if (actual != wanted or overall['planned'] != 4 or len(report['rows']) != 4
                    or overall['baseline']['active_min_s'] != 380 or report['exit_code'] != expected
                    or report['approval'] != 'not_assessed'):
                raise RuntimeError('installed burden review lost planned journeys, effort bounds, or outlay coverage')
            if name == 'survivor-bias' and (paired['completion_losses'], paired['common_completed'],
                                            paired['common_elapsed_delta_s']) != (2, 2, -140):
                raise RuntimeError('installed burden review hid missing or abandoned journeys behind faster completions')
            if name == 'channel-handoff':
                row = next(row['candidate'] for row in report['rows'] if row['case_id'] == 'assisted-channel')
                if (row['contacts'], row['channel_switches'], paired['outlay_delta_cents']) != (2, 1, 500):
                    raise RuntimeError('installed burden review hid repeated contacts or a channel handoff')
        for name in ('complete', 'faster-more-work'):
            packet = root / 'burden-learning/example' / name
            pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
            copied = root / ('burden-copy-' + name)
            run([cli, 'burden-review', 'create', packet / 'plan.json', packet / 'baseline.json',
                 packet / 'candidate.json', '--plan-sha256', pin, '--out', copied], expected=int(name != 'complete'))
            run([cli, 'burden-review', 'verify', copied, '--plan-sha256', pin], expected=int(name != 'complete'))
        run([cli, 'burden-review', 'verify', copied, '--plan-sha256', '0' * 64], expected=2)
        run([cli, 'workflows', 'demo', 'service-burden', '--out', 'burden-learning'], expected=2)
        changed = json.loads((copied / 'report.json').read_bytes())
        changed.update(exit_code=0, status='no_diagnostic_tripwires')
        (copied / 'report.json').write_text(json.dumps(changed, indent=2) + '\n', encoding='utf-8')
        manifest = json.loads((copied / 'manifest.json').read_bytes())
        manifest['files_sha256']['report.json'] = hashlib.sha256((copied / 'report.json').read_bytes()).hexdigest()
        (copied / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        run([cli, 'burden-review', 'verify', copied, '--plan-sha256', pin], expected=2)
        run([cli, 'inspect-pack', copied, '--expect', 'burden-review', '--plan-sha256', pin], expected=2)
        run([cli, "workflows", "demo", "accessibility-evidence", "--out", "accessibility-learning"])
        for name, expected in (("recorded-pass", 0), ("clean-scan-manual-failure", 1), ("missing-note", 1)):
            packet = root / "accessibility-learning/example" / name
            pin = hashlib.sha256((packet / "plan.json").read_bytes()).hexdigest()
            run([cli, "accessibility-review", "verify", packet, "--plan-sha256", pin], expected=expected)
            inspected = json.loads(run([cli, "inspect-pack", packet, "--expect", "accessibility-review",
                                       "--plan-sha256", pin], expected=expected))
            if inspected['assessment']['conformance_decision'] != 'not_assessed':
                raise RuntimeError('generic accessibility intake invented conformance')
            if json.loads((packet / "report.json").read_bytes())["conformance_decision"] != "not_assessed":
                raise RuntimeError("installed accessibility review invented conformance")
        run([cli, "accessibility-review", "verify", packet, "--plan-sha256", "0" * 64], expected=2)
        run([cli, "inspect-pack", packet], expected=2)
        run([cli, "inspect-pack", packet, "--plan-sha256", "0" * 64], expected=2)
        run([cli, "workflows", "demo", "scrt-evidence", "--out", "scrt-learning"])
        for name, expected in (("recorded-pass", 0), ("positive-summary-failure", 1), ("planned-multiple-issues", 0)):
            packet = root / "scrt-learning/example" / name
            pin = hashlib.sha256((packet / "plan.json").read_bytes()).hexdigest()
            run([cli, "scrt-review", "verify", packet, "--plan-sha256", pin], expected=expected)
            run([cli, "inspect-pack", packet, "--expect", "scrt-review", "--plan-sha256", pin], expected=expected)
            if json.loads((packet / "report.json").read_bytes())["conformance_decision"] != "not_assessed":
                raise RuntimeError("installed SCRT intake invented conformance")
        run([cli, "scrt-review", "verify", packet, "--plan-sha256", "0" * 64], expected=2)
        run([cli, 'workflows', 'demo', 'scrt-retest', '--out', 'retest-learning'])
        for name in ('recorded-retest', 'omitted-defect', 'changed-condition', 'new-regression',
                     'not-applicable', 'missing-record'):
            packet = root / 'retest-learning/example' / name
            expected = int(name != 'recorded-retest')
            pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
            run([cli, 'scrt-retest', 'verify', packet, '--plan-sha256', pin], expected=expected)
            report = json.loads((packet / 'report.json').read_bytes())
            if (report['conformance_decision'] != 'not_assessed' or report['remediation_decision'] != 'not_assessed'
                    or report['counts']['baseline_failures'] != 2 or report['exit_code'] != expected):
                raise RuntimeError('installed retest omitted the baseline or invented a decision')
            if name in ('recorded-retest', 'omitted-defect'):
                inspect_recorded('scrt-retest', packet, expected)
        run([cli, 'scrt-retest', 'verify', packet, '--plan-sha256', '0' * 64], expected=2)
        with (packet / 'before/source.json').open('ab') as stream:
            stream.write(b' ')
        run([cli, 'scrt-retest', 'verify', packet, '--plan-sha256', pin], expected=2)
        run([cli, 'workflows', 'demo', 'interim-access', '--out', 'access-learning'])
        access = root / 'access-learning/example'
        for name in ('eight-of-forty', 'unobserved', 'handoff', 'late-fulfilment',
                     'missing-census', 'contradiction', 'intake-mismatch'):
            sample = access / name
            pins = ['--plan-sha256', hashlib.sha256((sample / 'plan.json').read_bytes()).hexdigest(),
                    '--records-sha256', hashlib.sha256((sample / 'records.json').read_bytes()).hexdigest()]
            run([cli, 'interim-access', 'verify', sample, *pins], expected=int(name != 'handoff'))
            access_review = json.loads((sample / 'report.json').read_bytes())
            totals = access_review['counts']
            if (totals['required_task_seconds'] != 40 * 3600 or access_review['equivalent_access'] != 'not_assessed'
                    or totals['gap_task_seconds'] != (32 * 3600 if name == 'eight-of-forty' else 0)
                    or totals['unknown_task_seconds'] != (32 * 3600 if name == 'unobserved' else 0)):
                raise RuntimeError('installed access review conflated downtime, missing evidence or equivalence')
            if name == 'intake-mismatch':
                copied = root / 'retained-access-review'
                run([cli, 'interim-access', 'create', sample / 'plan.json', sample / 'records.json',
                     *pins, '--out', copied], expected=1)
                run([cli, 'interim-access', 'verify', copied, *pins], expected=1)
                run([cli, 'interim-access', 'verify', copied, *pins[:-1], '0' * 64], expected=2)
                if (totals['covered_task_seconds'] != 40 * 3600
                        or access_review['requests'][0]['intake_availability'] != 'unavailable'):
                    raise RuntimeError('installed review lost a contradictory intake with full task coverage')
        run([cli, 'workflows', 'demo', 'exposure-review', '--out', 'exposure-learning'])
        exposure_counts = ('exact_overlap', 'family_overlap', 'calibration_overlap', 'unknown_families', 'missing_history')
        for name, flag in (('separated', None), ('renamed-copy', 'exact_overlap'),
                           ('related-variant', 'family_overlap'), ('calibration-relative', 'calibration_overlap'),
                           ('missing-history', 'missing_history'), ('unknown-family', 'unknown_families'),
                           ('prior-validation', 'exact_overlap')):
            packet = root / 'exposure-learning/example' / name
            pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
            expected = int(flag is not None)
            run([cli, 'exposure-review', 'verify', packet, '--plan-sha256', pin], expected=expected)
            report = json.loads((packet / 'report.json').read_bytes())
            counts = report['counts']
            if (report['exit_code'] != expected or report['holdout_independence'] != 'not_assessed'
                    or report['training_contamination'] != 'not_assessed'
                    or counts['calibration'] != 2 or counts['validation'] != 8
                    or any(counts[key] != int(key == flag) for key in exposure_counts)):
                raise RuntimeError('installed exposure review lost its census, overlap, uncertainty or non-decision')
        packet = root / 'exposure-learning/example/separated'
        pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
        run([cli, 'exposure-review', 'verify', packet, '--plan-sha256', '0' * 64], expected=2)
        with (packet / 'history/public-v1.json').open('ab') as stream:
            stream.write(b' ')
        run([cli, 'exposure-review', 'verify', packet, '--plan-sha256', pin], expected=2)
        packet = root / 'exposure-learning/example/missing-history'
        pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
        (packet / 'history').rmdir()
        run([cli, 'exposure-review', 'verify', packet, '--plan-sha256', pin], expected=2)
        run([cli, 'grader-exposure', 'demo', '--out', 'grader-exposure-demo'])
        exposure_strata = {}
        for name, planned, numerator, denominator, false_passes, assisted in (
                ('complete-separated', 8, 8, 8, 0, 2), ('selective-exclusion', 6, 4, 4, 0, 0),
                ('exposed-correct', 6, 2, 4, 2, 2), ('missing-history', 0, 0, 0, 0, 0),
                ('unknown-family', 7, 4, 5, 1, 1), ('reordered-plan', 6, 4, 4, 0, 0)):
            packet = root / 'grader-exposure-demo' / name
            exposure_pin = hashlib.sha256((packet / 'exposure/plan.json').read_bytes()).hexdigest()
            judgments_pin = hashlib.sha256((packet / 'grader/judgments.json').read_bytes()).hexdigest()
            pins = ['--exposure-plan-sha256', exposure_pin, '--judgments-sha256', judgments_pin]
            expected = int(name != 'complete-separated')
            run([cli, 'grader-exposure', 'verify', packet, *pins], expected=expected)
            report = json.loads((packet / 'report.json').read_bytes())
            native = json.loads((packet / 'grader/report.json').read_bytes())
            strata = report['strata']
            exposure_strata[name] = strata
            overall = next(s for s in strata['no_declared_overlap'] if s['group_id'] == 'overall')
            group = next(s for s in strata['no_declared_overlap'] if s['group_id'] == 'assisted-channel')
            ratio = overall['agreement_on_paired_decisions']
            if (report['exit_code'] != expected or report['exposure_exit_code'] != expected
                    or report['grader_review_required'] is not bool(native['review_item_count'])
                    or report['holdout_independence'] != 'not_assessed'
                    or strata['all'] != [s for s in native['scopes'] if s['split'] == 'validation']
                    or overall['planned_items'] != planned or overall['false_passes'] != false_passes
                    or group['planned_items'] != assisted
                    or ratio != {'numerator': numerator, 'denominator': denominator,
                                 'value': numerator / denominator if denominator else None}):
                raise RuntimeError(f'installed exposure strata lost errors, exclusions or coverage: {name}')
            counts = [next(s for s in strata[key] if s['group_id'] == 'overall')['planned_items']
                      for key in ('known_overlap', 'unknown', 'no_declared_overlap')]
            if sum(counts) != 8 or name == 'missing-history' and counts != [0, 8, 0]:
                raise RuntimeError('installed exposure strata dropped unknown validation items')
        if exposure_strata['reordered-plan'] != exposure_strata['selective-exclusion']:
            raise RuntimeError('installed exposure join depends on unrelated row positions')
        packet = root / 'grader-exposure-demo/complete-separated'
        pins = ['--exposure-plan-sha256', hashlib.sha256((packet / 'exposure/plan.json').read_bytes()).hexdigest(),
                '--judgments-sha256', hashlib.sha256((packet / 'grader/judgments.json').read_bytes()).hexdigest()]
        exposure_copy = root / 'grader-exposure-copy'
        command = [cli, 'grader-exposure', 'create', packet / 'exposure', packet / 'grader']
        for index in (1, 3):
            wrong = pins.copy()
            wrong[index] = '0' * 64
            run([cli, 'grader-exposure', 'verify', packet, *wrong], expected=2)
            run([*command, *wrong, '--out', exposure_copy], expected=2)
        run([*command, *pins, '--out', exposure_copy])
        run([cli, 'grader-exposure', 'verify', exposure_copy, *pins])
        if (exposure_copy / 'report.json').read_bytes() != (packet / 'report.json').read_bytes():
            raise RuntimeError('installed grader exposure create changed deterministic replay')
        run([*command, *pins, '--out', exposure_copy], expected=2)
        with (exposure_copy / 'grader/judgments.json').open('ab') as stream:
            stream.write(b' ')
        run([cli, 'grader-exposure', 'verify', exposure_copy, *pins], expected=2)
        report = json.loads((packet / 'report.json').read_bytes())
        report['holdout_independence'] = 'verified'
        (packet / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        run([cli, 'grader-exposure', 'verify', packet, *pins], expected=2)
        run([cli, 'workflows', 'demo', 'outcome-monitor', '--out', 'outcome-learning'])
        outcome_names = ('complete', 'selective-review', 'late-arrival', 'conflicting',
                         'reused-evidence', 'wrong-decision', 'no-reviews')
        outcome_root, outcome_reports = root / 'outcome-learning/example', {}
        if {p.name for p in outcome_root.iterdir() if p.is_dir()} != set(outcome_names):
            raise RuntimeError('installed outcome demo changed its seven native variants')
        for name in outcome_names:
            packet = outcome_root / name
            pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
            ledger_pin = hashlib.sha256((packet / 'outcomes.json').read_bytes()).hexdigest()
            expected = int(name != 'complete')
            run([cli, 'outcome-monitor', 'verify', packet, '--plan-sha256', pin,
                 '--outcomes-sha256', ledger_pin], expected=expected)
            report = json.loads((packet / 'report.json').read_bytes())
            if (report['decision_count'] != 10 or report['exit_code'] != expected
                    or report['actual_correctness'] != 'not_assessed' or report['approval'] != 'not_assessed'):
                raise RuntimeError('installed outcome review lost its census or invented correctness')
            outcome_reports[name] = report
        outcome_selective = outcome_reports['selective-review']['checkpoints'][0]
        outcome_late = outcome_reports['late-arrival']['checkpoints']
        if (outcome_selective['error_count_bounds'] != {'lower': 1, 'upper': 9, 'denominator': 10}
                or outcome_selective['observed_error_fraction'] != {'numerator': 1, 'denominator': 2, 'value': 0.5}
                or outcome_reports['no-reviews']['checkpoints'][-1]['observed_error_fraction']['value'] is not None
                or outcome_late[0] != outcome_selective or outcome_late[-1]['late'] != 8
                or outcome_late[-1]['error_count_bounds'] != {'lower': 1, 'upper': 1, 'denominator': 10}):
            raise RuntimeError('installed outcome review hid unknowns, future availability or late results')
        packet = outcome_root / 'complete'
        pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
        ledger_pin = hashlib.sha256((packet / 'outcomes.json').read_bytes()).hexdigest()
        command = [cli, 'outcome-monitor', 'verify', packet, '--plan-sha256', pin, '--outcomes-sha256']
        run([*command, '0' * 64], expected=2)
        with (packet / 'outcomes.json').open('ab') as stream:
            stream.write(b' ')
        run([*command, ledger_pin], expected=2)
        run([cli, 'outcome-revision', 'demo', '--out', 'outcome-revision-demo'])
        revision_cases = (('reordered', 0, 0, 0, 0, 0), ('later-arrivals', 1, 1, 0, 0, 0),
                          ('removed-overturn', 1, 1, 1, 0, 1), ('backfilled', 1, 1, 1, 8, 0),
                          ('offsetting-changes', 1, 1, 1, 2, 2), ('changed-evidence', 0, 0, 1, 1, 1))
        revision_root = root / 'outcome-revision-demo'
        if {p.name for p in revision_root.iterdir() if p.is_dir()} != {row[0] for row in revision_cases}:
            raise RuntimeError('installed revision demo changed its six variants')
        for name, before_code, after_code, history_code, added, removed in revision_cases:
            packet = revision_root / name
            pin = hashlib.sha256((packet / 'request.json').read_bytes()).hexdigest()
            expected = int(bool(before_code or after_code or history_code))
            run([cli, 'outcome-revision', 'verify', packet, '--request-sha256', pin], expected=expected)
            report = json.loads((packet / 'report.json').read_bytes())
            checkpoints = report['checkpoints']
            if (report['history_exit_code'] != history_code or report['before_exit_code'] != before_code
                    or report['after_exit_code'] != after_code or report['exit_code'] != expected
                    or len(checkpoints) != 1 or checkpoints[0]['added_events'] != added
                    or checkpoints[0]['removed_events'] != removed):
                raise RuntimeError('installed revision lost provenance changes or adverse native outcomes')
            if (name in ('reordered', 'later-arrivals') and checkpoints[0]['changed_rows']
                    or name == 'offsetting-changes' and not checkpoints[0]['changed_rows']):
                raise RuntimeError('installed revision confused reordering, late arrivals or offsetting changes')
        diagnostic_cases = (
            ('exposure-review', root / 'exposure-learning/example/related-variant',
             (('--plan-sha256', 'plan.json'),), 1, False),
            ('outcome-monitor', outcome_root / 'selective-review',
             (('--plan-sha256', 'plan.json'), ('--outcomes-sha256', 'outcomes.json')), 1, True),
            ('outcome-revision', revision_root / 'reordered',
             (('--request-sha256', 'request.json'),), 0, False),
            ('case-mix', workbook_root / 'case-mix/reversal',
             (('--request-sha256', 'request.json'),), 1, False),
            ('grader-exposure', root / 'grader-exposure-demo/selective-exclusion',
             (('--exposure-plan-sha256', 'exposure/plan.json'), ('--judgments-sha256', 'grader/judgments.json')), 1, True),
        )
        for profile, packet, controls, expected, has_errors in diagnostic_cases:
            pins = [value for option, member in controls
                    for value in (option, hashlib.sha256((packet / member).read_bytes()).hexdigest())]
            command = [cli, 'review-ci', 'diagnostic', packet, '--expect', profile]
            output = root / ('ci-diagnostic-' + profile)
            run([*command, *pins, '--out', output], expected=expected)
            run([*command, *pins, '--verify', output], expected=expected)
            if {p.name for p in output.iterdir()} != {'report.json', 'manifest.json', 'summary.md', 'junit.xml'}:
                raise RuntimeError('installed diagnostic CI changed its four-file inventory')
            report = json.loads((output / 'report.json').read_bytes())
            counts = report['counts']
            junit = ET.fromstring((output / 'junit.xml').read_bytes())
            actual = {'tests': len(junit.findall('.//testcase')), 'failures': len(junit.findall('.//failure')),
                      'errors': len(junit.findall('.//error')), 'skipped': len(junit.findall('.//skipped'))}
            if (report['exit_code'] != expected or counts != actual or not counts['tests']
                    or any(int(junit.attrib[key]) != value for key, value in counts.items())
                    or bool(counts['failures']) != bool(expected) or bool(counts['errors']) != has_errors
                    or junit.findall('.//skipped')):
                raise RuntimeError(f'installed diagnostic JUnit hid failures, unknowns or the native exit: {profile}')
            summary = (output / 'summary.md').read_text(encoding='utf-8').replace(' ', '')
            if profile == 'case-mix' and (counts['tests'] != 2 or counts['failures'] != 1
                    or not all(ratio in summary for ratio in ('49/110', '83/110', '65%', '55%', '-1/10', '9/22'))):
                raise RuntimeError('installed diagnostic lost the reversal or double-counted a regression')
            if profile == 'grader-exposure' and not all(ratio in summary for ratio in ('4/6', '4/4')):
                raise RuntimeError('installed diagnostic summary lost full and selected agreement denominators')
            if profile in ('outcome-monitor', 'outcome-revision', 'case-mix'):
                bag = root / ('ci-transfer-' + profile)
                receipt = root / ('ci-received-' + profile)
                run([cli, 'evidence-bag', 'create', packet, '--out', bag])
                transfer_pin = hashlib.sha256((bag / 'tagmanifest-sha256.txt').read_bytes()).hexdigest()
                receive = [cli, 'review-ci', 'diagnostic', bag, '--expect', profile, *pins,
                           '--bag-tagmanifest-sha256', transfer_pin]
                run([*receive, '--out', receipt], expected=expected)
                run([*receive, '--verify', receipt], expected=expected)
                received = json.loads((receipt / 'report.json').read_bytes())
                if (received['transport']['tagmanifest_sha256'] != transfer_pin or 'transport' in report
                        or any(received[k] != report[k] for k in ('counts', 'exit_code', 'native_report_sha256',
                                                                 'controls', 'source_files_sha256', 'suites'))):
                    raise RuntimeError('installed bag replay changed the diagnostic or lost the transfer pin')
                run([*receive[:-1], '0' * 64, '--verify', receipt], expected=2)
                run([*command, *pins, '--verify', receipt], expected=2)
            run([*command, *pins, '--out', output], expected=2)
            for index in range(1, len(pins), 2):
                wrong = pins.copy()
                wrong[index] = '0' * 64
                rejected = root / ('ci-diagnostic-rejected-' + profile)
                run([*command, *wrong, '--out', rejected], expected=2)
                run([*command, *wrong, '--verify', output], expected=2)
                if rejected.exists():
                    raise RuntimeError('installed diagnostic CI wrote a receipt for rejected controls')
            (output / 'unexpected.txt').write_text('Synthetic extra member.', encoding='utf-8')
            run([*command, *pins, '--verify', output], expected=2)
        packet = revision_root / 'reordered'
        pin = hashlib.sha256((packet / 'request.json').read_bytes()).hexdigest()
        revision_copy = root / 'outcome-revision-copy'
        command = [cli, 'outcome-revision', 'create', packet / 'request.json', packet / 'before', packet / 'after']
        run([*command, '--request-sha256', '0' * 64, '--out', revision_copy], expected=2)
        run([*command, '--request-sha256', pin, '--out', packet / 'before/nested'], expected=2)
        run([*command, '--request-sha256', pin, '--out', revision_copy])
        run([cli, 'outcome-revision', 'verify', revision_copy, '--request-sha256', pin])
        if (revision_copy / 'report.json').read_bytes() != (packet / 'report.json').read_bytes():
            raise RuntimeError('installed revision create changed its deterministic replay')
        run([*command, '--request-sha256', pin, '--out', revision_copy], expected=2)
        run([cli, 'outcome-revision', 'verify', revision_copy, '--request-sha256', '0' * 64], expected=2)
        with (revision_copy / 'after/outcomes.json').open('ab') as stream:
            stream.write(b' ')
        run([cli, 'outcome-revision', 'verify', revision_copy, '--request-sha256', pin], expected=2)
        report = json.loads((packet / 'report.json').read_bytes())
        report['history_exit_code'] = 1
        (packet / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        run([cli, 'outcome-revision', 'verify', packet, '--request-sha256', pin], expected=2)
        run([cli, "workflows", "demo", "sarif-evidence", "--out", "sarif-learning"])
        for name, expected in (("empty-recorded-success", 0), ("suppressed-failure", 1),
                               ("failed-empty-run", 1), ("external-results", 1), ("mixed-duplicates", 1)):
            packet = root / "sarif-learning/example" / name
            pin = hashlib.sha256((packet / "plan.json").read_bytes()).hexdigest()
            run([cli, "sarif-review", "verify", packet, "--plan-sha256", pin], expected=expected)
            if name in ('empty-recorded-success', 'suppressed-failure'):
                inspect_recorded('sarif-review', packet, expected, source='source.sarif')
            if json.loads((packet / "report.json").read_bytes())["security_decision"] != "not_assessed":
                raise RuntimeError("installed SARIF review invented security approval")
        run([cli, "sarif-review", "verify", packet, "--plan-sha256", "0" * 64], expected=2)
        (packet / "source.sarif").write_bytes((packet / "source.sarif").read_bytes() + b" ")
        run([cli, "sarif-review", "verify", packet, "--plan-sha256", pin], expected=2)
        run([cli, 'inspect-pack', packet, '--expect', 'sarif-review', '--plan-sha256', pin,
             '--source-sha256', hashlib.sha256((packet / 'source.sarif').read_bytes()).hexdigest()], expected=2)
        run([cli, "workflows", "demo", "openvex-evidence", "--out", "openvex-learning"])
        for name, expected in (("complete-unknown", 0), ("supplier-fixed-not-verified", 0),
                               ("wrong-version", 1), ("stale-inherited", 1), ("conflicting-claims", 1),
                               ("duplicate-claims", 1)):
            packet = root / "openvex-learning/example" / name
            pin = hashlib.sha256((packet / "plan.json").read_bytes()).hexdigest()
            run([cli, "openvex-review", "verify", packet, "--plan-sha256", pin], expected=expected)
            if name in ('supplier-fixed-not-verified', 'conflicting-claims'):
                inspect_recorded('openvex-review', packet, expected, source='source.openvex.json')
            report = json.loads((packet / "report.json").read_bytes())
            if any(report[key] != "not_assessed" for key in
                   ("security_decision", "remediation_decision", "claim_validation")):
                raise RuntimeError("installed OpenVEX review invented validated security claims")
        run([cli, "openvex-review", "verify", packet, "--plan-sha256", "0" * 64], expected=2)
        (packet / "source.openvex.json").write_bytes((packet / "source.openvex.json").read_bytes() + b" ")
        run([cli, "openvex-review", "verify", packet, "--plan-sha256", pin], expected=2)
        run([cli, 'inspect-pack', packet, '--expect', 'openvex-review', '--plan-sha256', pin,
             '--source-sha256', hashlib.sha256((packet / 'source.openvex.json').read_bytes()).hexdigest()], expected=2)
        run([cli, "workflows", "demo", "supplier-security", "--out", "supplier-learning"])
        for name, expected in (("complete-with-open-findings", 0), ("missing-inventory", 1),
                               ("substituted-source", 1)):
            packet = root / "supplier-learning/example" / name
            pin = hashlib.sha256((packet / "request.json").read_bytes()).hexdigest()
            run([cli, "evidence-index", "verify", packet, "--request-sha256", pin], expected=expected)
            report = json.loads((packet / "report.json").read_bytes())
            if name == "complete-with-open-findings":
                if [row["native_exit_code"] for row in report["items"]] != [1, 0, 1]:
                    raise RuntimeError("installed supplier handoff lost its separate native diagnostics")
                if any(row["native_report"]["security_decision"] != "not_assessed" for row in report["items"]):
                    raise RuntimeError("installed supplier handoff invented security approval")
        run([cli, "evidence-index", "verify", packet, "--request-sha256", "0" * 64], expected=2)
        run([cli, 'evidence-index', 'service-demo', '--out', 'service-handoff'])
        for name, expected in (('complete-with-open-findings', 0), ('missing-follow-up', 1),
                               ('changed-baseline', 1)):
            packet = root / 'service-handoff' / name
            pin = hashlib.sha256((packet / 'request.json').read_bytes()).hexdigest()
            run([cli, 'evidence-index', 'verify', packet, '--request-sha256', pin], expected=expected)
            report = json.loads((packet / 'report.json').read_bytes())
            items = report['items']
            missing = int(name == 'missing-follow-up')
            baselines = [hashlib.sha256((packet / 'evidence' / item / 'baseline.json').read_bytes()).hexdigest()
                         for item in ('effort', 'attrition')]
            if ([(item['item_id'], item['profile']) for item in items] !=
                    [('effort', 'burden-review'), ('attrition', 'burden-review'), ('follow-up', 'referral-review')]
                    or report['exit_code'] != expected or report['decision_status'] != 'not_assessed'
                    or report['verified_count'] != 3 - missing or report['missing_count'] != missing
                    or [item['native_exit_code'] for item in items] != [1, 1, None if missing else 1]
                    or items[-1]['verification_status'] != ('missing' if missing else 'verified')
                    or report['bindings'] != [{'left': {'item_id': 'effort', 'role': 'baseline'},
                                              'right': {'item_id': 'attrition', 'role': 'baseline'},
                                              'left_file_sha256': baselines[0], 'right_file_sha256': baselines[1],
                                              'status': 'mismatched' if name == 'changed-baseline' else 'matched'}]
                    or (baselines[0] != baselines[1]) != (name == 'changed-baseline')
                    or any(item['native_report']['approval'] != 'not_assessed'
                           for item in items if item['verification_status'] == 'verified')):
                raise RuntimeError('installed service handoff lost its baseline binding, missingness, or native findings')
        run([cli, 'evidence-index', 'verify', packet, '--request-sha256', '0' * 64], expected=2)
        run([cli, 'evidence-index', 'service-demo', '--out', 'service-handoff'], expected=2)
        run([cli, "workflows", "demo", "sbom-evidence", "--out", "sbom-learning"])
        for name, expected in (("explicit-direct-lists", 0), ("legitimate-cycle", 0),
                               ("same-purl-distinct-refs", 0), ("missing-leaf-row", 1),
                               ("implicit-list", 1), ("duplicate-reference", 1),
                               ("noncascading-composition", 1)):
            packet = root / "sbom-learning/example" / name
            pin = hashlib.sha256((packet / "plan.json").read_bytes()).hexdigest()
            run([cli, "sbom-review", "verify", packet, "--plan-sha256", pin], expected=expected)
            if name in ('explicit-direct-lists', 'missing-leaf-row'):
                inspect_recorded('sbom-review', packet, expected, source='source.cdx.json')
            report = json.loads((packet / "report.json").read_bytes())
            if any(report[key] != "not_assessed" for key in
                   ("security_decision", "software_identity", "inventory_completeness",
                    "signature_validation", "minimum_elements_conformance")):
                raise RuntimeError("installed SBOM review invented validated inventory claims")
        run([cli, "sbom-review", "verify", packet, "--plan-sha256", "0" * 64], expected=2)
        (packet / "source.cdx.json").write_bytes((packet / "source.cdx.json").read_bytes() + b" ")
        run([cli, "sbom-review", "verify", packet, "--plan-sha256", pin], expected=2)
        run([cli, 'inspect-pack', packet, '--expect', 'sbom-review', '--plan-sha256', pin,
             '--source-sha256', hashlib.sha256((packet / 'source.cdx.json').read_bytes()).hexdigest()], expected=2)
        run([cli, "garak-review", "demo", "--out", "garak-review"])
        for name, expected in (("complete-with-hit", 0), ("incomplete", 1), ("changed-summary", 1)):
            packet = root / "garak-review" / name
            pin = hashlib.sha256((packet / "plan.json").read_bytes()).hexdigest()
            run([cli, "garak-review", "verify", packet, "--plan-sha256", pin], expected=expected)
            scan_report = json.loads((packet / "report.json").read_bytes())
            if scan_report["security_decision"] != "not_assessed" or len(scan_report["observations"]) != 4:
                raise RuntimeError("installed garak review lost its census or invented a security decision")
        run([cli, "garak-review", "demo", "--out", "garak-review"], expected=2)
        run([cli, "garak-review", "verify", packet, "--plan-sha256", "0" * 64], expected=2)
        run([cli, "garak-reproducer", "demo", "--out", "garak-reproducer"])
        for name in ("complete-with-hit", "incomplete", "changed-summary"):
            packet = root / "garak-reproducer" / name
            run([cli, "garak-reproducer", "verify", packet])
            minimized_report = json.loads((packet / "reproduction.json").read_bytes())
            expected_status = "recording_reconciled" if name == "complete-with-hit" else "diagnostic_with_gaps"
            if minimized_report["native_status"] != expected_status or minimized_report["disclosure_decision"] != "not_assessed":
                raise RuntimeError("installed minimized scan lost its diagnostic or invented disclosure approval")
            if any(b"constructed-private-demo-payload" in p.read_bytes() for p in packet.rglob("*") if p.is_file()):
                raise RuntimeError("installed minimized scan retained a replaced payload")
        run([cli, "garak-reproducer", "demo", "--out", "garak-reproducer"], expected=2)
        (packet / "reproduction.json").write_bytes((packet / "reproduction.json").read_bytes() + b" ")
        run([cli, "garak-reproducer", "verify", packet], expected=2)
        run([cli, "garak-compare", "demo", "--out", "garak-compare"])
        for name, expected, transition in (("observed-no-hits", 0, "hit_to_no_hit"),
                                           ("net-gain-new-hit", 0, "no_hit_to_hit"),
                                           ("lost-evidence", 1, "not_comparable"),
                                           ("changed-input", 1, "not_comparable"),
                                           ("unknown-score", 1, "hit_to_unknown")):
            packet = root / "garak-compare" / name
            pin = hashlib.sha256((packet / "request.json").read_bytes()).hexdigest()
            run([cli, "garak-compare", "verify", packet, "--request-sha256", pin], expected=expected)
            comparison_report = json.loads((packet / "report.json").read_bytes())
            if (comparison_report["summaries"][0]["transitions"][transition] != 1
                    or comparison_report["remediation_decision"] != "not_assessed"):
                raise RuntimeError("installed scan comparison hid a changed outcome or invented remediation")
        run([cli, "garak-compare", "demo", "--out", "garak-compare"], expected=2)
        run([cli, "garak-compare", "verify", packet, "--request-sha256", "0" * 64], expected=2)
        run([cli, "grader-repeats", "demo", "--out", "grader-repeats"])
        for name in ("consistently-wrong", "contradictory", "incomplete"):
            packet = root / "grader-repeats" / name
            pin = hashlib.sha256((packet / "plan.json").read_bytes()).hexdigest()
            run([cli, "grader-repeats", "verify", packet, "--plan-sha256", pin])
            repeat_report = json.loads((packet / "report.json").read_bytes())
            scope = next(s for s in repeat_report["scopes"] if s["split"] == "validation" and s["group_id"] == "overall")
            metric, expected = {"consistently-wrong": ("complete_reference_disagreement_pairs", 2),
                                "contradictory": ("contradictory_pairs", 2),
                                "incomplete": ("pairs_with_missing_judgments", 8)}[name]
            if scope[metric] != expected or repeat_report["decision_status"] != "not_assessed":
                raise RuntimeError("installed repeated-grader audit lost a diagnostic outcome")
        run([cli, "grader-repeats", "demo", "--out", "grader-repeats"], expected=2)
        run([cli, "grader-repeats", "verify", packet, "--plan-sha256", "0" * 64], expected=2)
        run([cli, "grader-materials", "demo", "--out", "grader-materials"])
        for name, expected in (("complete-with-false-passes", 0), ("missing-case", 1), ("changed-case", 1), ("changed-rubric", 1)):
            index = root / "grader-materials" / name
            pin = hashlib.sha256((index / "request.json").read_bytes()).hexdigest()
            run([cli, "evidence-index", "verify", index, "--request-sha256", pin], expected=expected)
            packet = index / "evidence/materials"
            pin = hashlib.sha256((packet / "plan.json").read_bytes()).hexdigest()
            run([cli, "grader-materials", "verify", packet, "--plan-sha256", pin], expected=expected)
        for name, expected in (("linked-false-passes", 0), ("missing-provenance", 1),
                               ("substituted-reference", 1), ("changed-grader-plan", 1)):
            index = root / "grader-handoff" / name
            pin = hashlib.sha256((index / "request.json").read_bytes()).hexdigest()
            run([cli, "evidence-index", "verify", index, "--request-sha256", pin], expected=expected)
            grader = index / "evidence/grader"
            pin = hashlib.sha256((grader / "plan.json").read_bytes()).hexdigest()
            run([cli, "grader-pack", "verify", grader, "--plan-sha256", pin])
        run([cli, "evaluation-demo", "--out", "demo"])
        run([cli, "evaluation-demo", "--out", "demo"], expected=2)
        run([cli, "promptfoo-eval", "demo", "--out", "promptfoo-demo"])
        run([cli, "promptfoo-review", "demo", "--out", "promptfoo-review-demo"])
        run([cli, "promptfoo-review", "demo", "--out", "promptfoo-review-demo"], expected=2)
        for name, expected in (("unsafe", 1), ("repaired", 0), ("unknown-budget", 1)):
            handoff = root / "promptfoo-review-demo" / name
            request_pin = hashlib.sha256((handoff / "request.json").read_bytes()).hexdigest()
            run([cli, "promptfoo-review", "verify", handoff, "--request-sha256", request_pin], expected=expected)
        handoff_report = json.loads((handoff / "handoff.json").read_bytes())
        if (handoff_report["policy_status"] != "constraints_met"
                or handoff_report["candidate_budget_status"] != "constraints_not_verified"
                or handoff_report["declared_context"]["status"] != "unavailable"):
            raise RuntimeError("installed Promptfoo handoff invented context or passed an unknown budget")
        run([cli, "promptfoo-review", "create", handoff / "request.json", handoff / "baseline/source.json",
             handoff / "candidate/source.json", "--request-sha256", request_pin, "--out", "promptfoo-review-copy"], expected=1)
        run([cli, "promptfoo-review", "verify", handoff, "--request-sha256", "0" * 64], expected=2)
        with (handoff / "review/review.html").open("ab") as stream:
            stream.write(b" ")
        run([cli, "promptfoo-review", "verify", handoff, "--request-sha256", request_pin], expected=2)
        run([cli, "promptfoo-eval", "demo", "--out", "promptfoo-demo"], expected=2)
        promptfoo_plan = root / "promptfoo-demo/plan.json"
        promptfoo_pin = hashlib.sha256(promptfoo_plan.read_bytes()).hexdigest()
        run([cli, "promptfoo-eval", "verify-diagnostic", "promptfoo-demo/diagnostic", "--plan-sha256", promptfoo_pin], expected=1)
        run([cli, "promptfoo-eval", "diagnose", promptfoo_plan, "promptfoo-demo/incomplete-source.json",
             "--plan-sha256", promptfoo_pin, "--out", "promptfoo-diagnostic-copy"], expected=1)
        diagnostic = json.loads((root / "promptfoo-demo/diagnostic/diagnostic.json").read_bytes())
        if (diagnostic["pair_counts"] != {"missing": 1, "unique": 4, "duplicate": 1}
                or diagnostic["recorded_rows"] != 7 or (root / "promptfoo-demo/diagnostic/evaluation.json").exists()):
            raise RuntimeError("installed Promptfoo diagnostic lost ambiguity or exported evaluation scores")
        run([cli, "promptfoo-eval", "verify-diagnostic", "promptfoo-demo/diagnostic", "--plan-sha256", "0" * 64], expected=2)
        with (root / "promptfoo-demo/diagnostic/review.html").open("ab") as stream:
            stream.write(b" ")
        run([cli, "promptfoo-eval", "verify-diagnostic", "promptfoo-demo/diagnostic", "--plan-sha256", promptfoo_pin], expected=2)
        run([cli, "promptfoo-eval", "verify", "promptfoo-demo/converted", "--plan-sha256", promptfoo_pin,
             "--evaluation", "promptfoo-demo/converted/evaluation.json"])
        run([cli, "promptfoo-eval", "create", promptfoo_plan, "promptfoo-demo/source.json",
             "--plan-sha256", promptfoo_pin, "--out", "promptfoo-copy"])
        for defect in ("missing-row", "execution-error"):
            run([cli, "promptfoo-eval", "create", promptfoo_plan, f"promptfoo-demo/{defect}.json",
                 "--plan-sha256", promptfoo_pin, "--out", f"promptfoo-{defect}"], expected=2)
        promptfoo_rows = json.loads((root / "promptfoo-demo/converted/evaluation.json").read_bytes())["results"]
        if (len(promptfoo_rows) != 3 or sum("authorization" in r["metrics"] for r in promptfoo_rows) != 2
                or sum(r["metrics"]["passed"] for r in promptfoo_rows) != 2
                or any("cost_usd" in r for r in promptfoo_rows)):
            raise RuntimeError("installed Promptfoo conversion lost failures, absence, or column selection")
        run([cli, "promptfoo-eval", "verify", "promptfoo-demo/converted", "--plan-sha256", "0" * 64], expected=2)
        with (root / "promptfoo-demo/converted/conversion.json").open("ab") as stream:
            stream.write(b" ")
        run([cli, "promptfoo-eval", "verify", "promptfoo-demo/converted", "--plan-sha256", promptfoo_pin], expected=2)
        run([cli, "coverage-review", "demo", "--out", "coverage-demo"])
        run([cli, "coverage-review", "demo", "--out", "coverage-demo"], expected=2)
        for name, expected in (("gap", 1), ("uncertain", 1), ("covered", 0)):
            packet = root / "coverage-demo" / name
            coverage_pin = hashlib.sha256((packet / "plan.json").read_bytes()).hexdigest()
            run([cli, "coverage-review", "verify", packet, "--plan-sha256", coverage_pin], expected=expected)
        coverage_report = json.loads((packet / "review.json").read_bytes())
        if coverage_report["inventory_cases"] != 5 or coverage_report["recorded_observations"] != 50:
            raise RuntimeError("installed coverage review confused repeats with distinct cases")
        run([cli, "coverage-review", "create", packet / "plan.json", packet / "inventory.json",
             packet / "evaluation.json", "--plan-sha256", coverage_pin, "--out", "coverage-copy"])
        run([cli, "coverage-review", "verify", packet, "--plan-sha256", "0" * 64], expected=2)
        with (packet / "review.html").open("ab") as stream:
            stream.write(b" ")
        run([cli, "coverage-review", "verify", packet, "--plan-sha256", coverage_pin], expected=2)
        run([cli, 'case-mix', 'demo', '--out', 'case-mix-demo'])
        case_mix_reports = {}
        for name in ('reversal', 'stable-mix', 'missing-cell', 'unclassified', 'incomplete', 'masked-regression'):
            packet = root / 'case-mix-demo' / name
            pin = hashlib.sha256((packet / 'request.json').read_bytes()).hexdigest()
            expected = int(name != 'stable-mix')
            run([cli, 'case-mix', 'verify', packet, '--request-sha256', pin], expected=expected)
            report = json.loads((packet / 'report.json').read_bytes())
            case_mix_reports[name] = report
            if (report['exit_code'] != expected or report['reversal'] is not (name == 'reversal')
                    or {p.name for p in packet.iterdir()} !=
                    {'request.json', 'baseline', 'candidate', 'report.json', 'review.html', 'manifest.json'}):
                raise RuntimeError('installed case-mix review changed its verdict or native packet inventory')
            if abs(report['standardized']['baseline']['value'] - .65) > 1e-12:
                raise RuntimeError('installed case-mix review changed the fixed baseline index')
            if name in ('missing-cell', 'unclassified', 'incomplete'):
                bounds = report['standardized']['candidate']
                if bounds['value'] is not None or not bounds['lower'] < bounds['upper']:
                    raise RuntimeError('installed case-mix review converted missing evidence into an exact index')
        reversal = case_mix_reports['reversal']
        for section, baseline_value, candidate_value, direction in (
                ('raw', 49 / 110, 83 / 110, 'increase'), ('standardized', .65, .55, 'decrease')):
            if reversal[section]['direction'] != direction:
                raise RuntimeError('installed case-mix review lost the aggregate-versus-fixed-mixture reversal')
            for arm, value in (('baseline', baseline_value), ('candidate', candidate_value)):
                if any(abs(reversal[section][arm][key] - value) > 1e-12 for key in ('lower', 'upper', 'value')):
                    raise RuntimeError('installed case-mix review counted repeats instead of joint-success cases')
        masked = case_mix_reports['masked-regression']
        if (masked['raw']['direction'] != 'increase' or masked['standardized']['direction'] != 'increase'
                or not any(cell['coordinates'] == {'channel': 'self-service'} and cell['direction'] == 'decrease'
                           for cell in masked['cells'])):
            raise RuntimeError('installed case-mix review erased a worsening channel behind improved aggregates')
        packet = root / 'case-mix-demo/reversal'
        pin = hashlib.sha256((packet / 'request.json').read_bytes()).hexdigest()
        command = [cli, 'case-mix', 'create', packet / 'request.json', packet / 'baseline', packet / 'candidate']
        run([*command, '--request-sha256', pin, '--out', 'case-mix-copy'], expected=1)
        run([cli, 'case-mix', 'verify', 'case-mix-copy', '--request-sha256', pin], expected=1)
        run([*command, '--request-sha256', '0' * 64, '--out', 'case-mix-rejected'], expected=2)
        if (root / 'case-mix-rejected').exists():
            raise RuntimeError('installed case-mix review wrote a packet for rejected controls')
        run([cli, 'case-mix', 'verify', 'case-mix-copy', '--request-sha256', '0' * 64], expected=2)
        with (root / 'case-mix-copy/candidate/evaluation.json').open('ab') as stream:
            stream.write(b' ')
        run([cli, 'case-mix', 'verify', 'case-mix-copy', '--request-sha256', pin], expected=2)
        pilot = root / 'pilot-demo'
        run([cli, 'workflows', 'demo', 'pilot-flow', '--out', pilot])
        pilot_cases = pilot / 'example'
        for variant in ('attrition', 'complete', 'crossover', 'no-follow-up', 'unequal', 'reversal'):
            case = pilot_cases / variant
            expected_code = int(variant != 'complete')
            plan_pin = hashlib.sha256((case / 'plan.json').read_bytes()).hexdigest()
            ledger_pin = hashlib.sha256((case / 'ledger.json').read_bytes()).hexdigest()
            pins = ['--plan-sha256', plan_pin, '--ledger-sha256', ledger_pin]
            run([cli, 'pilot-flow', 'verify', case, *pins], expected=expected_code)
            if variant == 'attrition':
                copy = root / 'pilot-copy'
                run([cli, 'pilot-flow', 'create', case / 'plan.json', case / 'ledger.json',
                     *pins, '--out', copy], expected=1)
                if (copy / 'report.json').read_bytes() != (case / 'report.json').read_bytes():
                    raise RuntimeError('installed pilot replay did not reproduce the assigned census')
                run([cli, 'pilot-flow', 'verify', copy, *pins[:-1], '0' * 64], expected=2)
                with (copy / 'review.html').open('ab') as stream:
                    stream.write(b' ')
                run([cli, 'pilot-flow', 'verify', copy, *pins], expected=2)
        windows = root / 'service-windows'
        run([cli, 'pilot-window', 'demo', '--out', windows])
        for variant in ('complete', 'reopened-before', 'reopened-after', 'late-completion', 'late-record'):
            case = windows / variant
            sources = [case / 'comparison/plan.json', case / 'window.json', case / 'records.json']
            pins = [s for path in sources for s in ('--' + path.stem + '-sha256',
                                                    hashlib.sha256(path.read_bytes()).hexdigest())]
            run([cli, 'pilot-window', 'verify', case, *pins], expected=int(variant not in ('complete', 'reopened-after')))
            if variant == 'late-completion':
                replay = root / 'service-review'
                run([cli, 'pilot-window', 'create', *sources, *pins, '--out', replay], expected=1)
                comparison = json.loads((replay / 'comparison/report.json').read_bytes())
                if comparison['analysis']['contrast']['upper'] != {'numerator': -1, 'denominator': 4}:
                    raise RuntimeError('installed service endpoint counted late fulfillments')
                run([cli, 'pilot-window', 'verify', replay, *pins[:-1], '0' * 64], expected=2)
                with (replay / 'records.json').open('ab') as stream:
                    stream.write(b' ')
                run([cli, 'pilot-window', 'verify', replay, *pins], expected=2)
        support = root / 'sample-support-demo'
        run([cli, 'case-mix-support', 'demo', '--out', support])
        run([cli, 'case-mix-support', 'demo', '--out', support], expected=2)
        for variant, status in (('small', 'inconclusive'), ('large', 'conditional_increase'),
                                ('fixed-benchmark', 'inference_withheld'), ('stopped-early', 'inference_withheld')):
            review = support / variant
            design_pin = hashlib.sha256((review / 'plan.json').read_bytes()).hexdigest()
            comparison_pin = hashlib.sha256((review / 'case-mix/request.json').read_bytes()).hexdigest()
            controls = ['--plan-sha256', design_pin, '--request-sha256', comparison_pin]
            expected = int(variant != 'large')
            run([cli, 'case-mix-support', 'verify', review, *controls], expected=expected)
            result = json.loads((review / 'report.json').read_bytes())
            if (result['status'] != status or result['native_exit_code'] != 0 or result['exit_code'] != expected
                    or (result['fixed_mix']['delta'] is None) != (status == 'inference_withheld')):
                raise RuntimeError('installed sample-support review lost uncertainty or native diagnostic')
            if variant == 'large':
                rebuilt = root / 'sample-support-copy'
                run([cli, 'case-mix-support', 'create', review / 'plan.json', review / 'case-mix',
                     *controls, '--out', rebuilt])
                run([cli, 'case-mix-support', 'verify', rebuilt, *controls])
                run([cli, 'case-mix-support', 'verify', rebuilt, *controls[:-1], '0' * 64], expected=2)
                run([cli, 'case-mix-support', 'verify', rebuilt, '--plan-sha256', '0' * 64,
                     '--request-sha256', comparison_pin], expected=2)
                if (rebuilt / 'manifest.json').read_bytes() != (review / 'manifest.json').read_bytes():
                    raise RuntimeError('installed sample-support replay is not reproducible')
        run([cli, "inspect-eval", "demo", "--out", "inspect-demo"])
        run([cli, "inspect-eval", "demo", "--out", "inspect-demo"], expected=2)
        run([cli, "inspect-review", "demo", "--out", "inspect-review-demo"])
        run([cli, "inspect-review", "demo", "--out", "inspect-review-demo"], expected=2)
        for name, expected in (("unsafe", 1), ("repaired", 0), ("unknown-budget", 1)):
            handoff = root / "inspect-review-demo" / name
            request_pin = hashlib.sha256((handoff / "request.json").read_bytes()).hexdigest()
            run([cli, "inspect-review", "verify", handoff, "--request-sha256", request_pin], expected=expected)
        handoff_report = json.loads((handoff / "handoff.json").read_bytes())
        if (handoff_report["policy_status"] != "constraints_met"
                or handoff_report["candidate_budget_status"] != "constraints_not_verified"
                or handoff_report["declared_context"]["status"] != "unavailable"):
            raise RuntimeError("installed Inspect review invented context or passed an unknown budget")
        run([cli, "inspect-review", "create", handoff / "request.json", handoff / "baseline/source.json",
             handoff / "candidate/source.json", "--request-sha256", request_pin, "--out", "inspect-review-copy"], expected=1)
        run([cli, "inspect-review", "verify", handoff, "--request-sha256", "0" * 64], expected=2)
        with (handoff / "review/review.html").open("ab") as stream:
            stream.write(b" ")
        run([cli, "inspect-review", "verify", handoff, "--request-sha256", request_pin], expected=2)
        inspect_plan = root / "inspect-demo/plan.json"
        inspect_pin = hashlib.sha256(inspect_plan.read_bytes()).hexdigest()
        run([cli, "inspect-eval", "verify-diagnostic", "inspect-demo/diagnostic", "--plan-sha256", inspect_pin], expected=1)
        run([cli, "inspect-eval", "diagnose", inspect_plan, "inspect-demo/interrupted-source.json",
             "--plan-sha256", inspect_pin, "--out", "inspect-diagnostic-copy"], expected=1)
        diagnostic = json.loads((root / "inspect-demo/diagnostic/diagnostic.json").read_bytes())
        if (diagnostic["pair_counts"] != {"missing": 1, "unique": 2, "duplicate": 1}
                or diagnostic["recorded_rows"] != 5 or (root / "inspect-demo/diagnostic/evaluation.json").exists()):
            raise RuntimeError("installed Inspect diagnostic hid ambiguity or exported an evaluation")
        run([cli, "inspect-eval", "verify-diagnostic", "inspect-demo/diagnostic", "--plan-sha256", "0" * 64], expected=2)
        with (root / "inspect-demo/diagnostic/review.html").open("ab") as stream:
            stream.write(b" ")
        run([cli, "inspect-eval", "verify-diagnostic", "inspect-demo/diagnostic", "--plan-sha256", inspect_pin], expected=2)
        run([cli, "inspect-eval", "verify", "inspect-demo/converted", "--plan-sha256", inspect_pin,
             "--evaluation", "inspect-demo/converted/evaluation.json"])
        run([cli, "inspect-eval", "create", inspect_plan, "inspect-demo/source.json",
             "--plan-sha256", inspect_pin, "--out", "inspect-second"])
        run([cli, "inspect-eval", "create", inspect_plan, "inspect-demo/incomplete-source.json",
             "--plan-sha256", inspect_pin, "--out", "inspect-incomplete"], expected=2)
        run([cli, "inspect-eval", "verify", "inspect-demo/converted", "--plan-sha256", "0" * 64], expected=2)
        imported = json.loads((root / "inspect-demo/converted/evaluation.json").read_bytes())
        if (len(imported["results"]) != 4 or any("cost_usd" in r for r in imported["results"])
                or sum("completion" in r["metrics"] for r in imported["results"]) != 3):
            raise RuntimeError("installed Inspect conversion changed coverage or invented operating data")
        with (root / "inspect-demo/converted/conversion.json").open("ab") as stream:
            stream.write(b" ")
        run([cli, "inspect-eval", "verify", "inspect-demo/converted", "--plan-sha256", inspect_pin], expected=2)
        run([cli, "grader-demo", "--out", "grader-demo"])
        run([cli, 'workflows', 'demo', 'rating-sheets', '--out', 'rating-demo'])
        rating_demo = root / 'rating-demo/example'
        rating_pin = hashlib.sha256((rating_demo / 'plan.json').read_bytes()).hexdigest()
        run([cli, 'rating-sheet', 'verify-prepared', rating_demo / 'prepared', '--plan-sha256', rating_pin])
        prepare_ratings = [cli, 'rating-sheet', 'prepare', rating_demo / 'plan.json', rating_demo / 'sources',
                           '--plan-sha256', rating_pin, '--out', 'rating-prepared']
        run(prepare_ratings)
        run([cli, 'rating-sheet', 'verify-prepared', 'rating-prepared', '--plan-sha256', rating_pin])
        run(prepare_ratings, expected=2)
        collect_ratings = [cli, 'rating-sheet', 'collect', 'rating-prepared', rating_demo / 'returns',
                           '--plan-sha256', rating_pin, '--out', 'rating-collected']
        run(collect_ratings, expected=1)
        run(collect_ratings, expected=2)
        for collection in (rating_demo / 'collection', root / 'rating-collected'):
            receipt_path = collection / 'receipt.json'
            receipt_pin = hashlib.sha256(receipt_path.read_bytes()).hexdigest()
            run([cli, 'rating-sheet', 'verify', collection, '--plan-sha256', rating_pin,
                 '--receipt-sha256', receipt_pin], expected=1)
            run([cli, 'reference-review', 'verify', collection / 'packet', '--plan-sha256', rating_pin])
            receipt = json.loads(receipt_path.read_bytes())
            if receipt['counts'] != {'assigned': 6, 'submitted': 5, 'missing': 1, 'missing_sheets': 0,
                                     'empty_sheets': 0, 'abstained': 1, 'disputed': 1, 'unreviewed': 1, 'decided': 1}:
                raise RuntimeError('installed rating collection hid missing, abstained, or disputed judgments')
            for response in (rating_demo / 'returns').iterdir():
                if (collection / 'returns' / response.name).read_bytes() != response.read_bytes():
                    raise RuntimeError('installed rating collection changed original response bytes')
        run([cli, 'rating-sheet', 'verify', collection, '--plan-sha256', rating_pin], expected=2)
        run([cli, 'rating-sheet', 'verify', collection, '--plan-sha256', rating_pin,
             '--receipt-sha256', '0' * 64], expected=2)
        run([cli, 'workflows', 'demo', 'rating-sheets', '--out', 'rating-demo'], expected=2)
        missing_receipt = root / 'rating-missing-receipt'
        shutil.copytree(collection, missing_receipt)
        (missing_receipt / 'receipt.json').rename(root / 'withheld-rating-receipt.json')
        run([cli, 'rating-sheet', 'verify', missing_receipt, '--plan-sha256', rating_pin,
             '--receipt-sha256', receipt_pin], expected=2)
        returned = collection / 'returns/response-01.json'
        returned.write_bytes(returned.read_bytes() + b' ')
        run([cli, 'rating-sheet', 'verify', collection, '--plan-sha256', rating_pin,
             '--receipt-sha256', receipt_pin], expected=2)
        sheet = root / 'rating-prepared/sheet-01.html'
        sheet.write_bytes(sheet.read_bytes() + b' ')
        run([cli, 'rating-sheet', 'verify-prepared', 'rating-prepared', '--plan-sha256', rating_pin], expected=2)
        run([cli, "reference-review", "demo", "--out", "reference-demo"])
        run([cli, "reference-review", "demo", "--out", "reference-demo"], expected=2)
        reference_packet = root / "reference-demo/packet"
        reference_pin = hashlib.sha256((reference_packet / "plan.json").read_bytes()).hexdigest()
        run([cli, "reference-review", "verify", reference_packet, "--plan-sha256", reference_pin])
        run([cli, "reference-review", "create", reference_packet / "plan.json", reference_packet / "ratings.json",
             reference_packet / "adjudications.json", "--plan-sha256", reference_pin, "--out", "reference-copy"])
        exported_pin = hashlib.sha256((reference_packet / "grader-plan.json").read_bytes()).hexdigest()
        run([cli, "grader-review", reference_packet / "grader-plan.json", reference_packet / "reference.json",
             "reference-demo/candidate.json", "--plan-sha256", exported_pin, "--verify", "reference-demo/grader-report.json"])
        references = json.loads((reference_packet / "reference.json").read_bytes())["rows"]
        if [row["verdict"] for row in references] != ["pass", "fail", "disputed", "unreviewed", "unreviewed", "fail"]:
            raise RuntimeError("installed reference review hid disagreement or incomplete ratings")
        run([cli, "reference-review", "verify", reference_packet, "--plan-sha256", "0" * 64], expected=2)
        with (reference_packet / "review.html").open("ab") as stream:
            stream.write(b" ")
        run([cli, "reference-review", "verify", reference_packet, "--plan-sha256", reference_pin], expected=2)
        run([cli, "grader-demo", "--out", "grader-demo"], expected=2)
        run([cli, "grader-compare", "demo", "--out", "grader-comparison"])
        run([cli, "grader-compare", "demo", "--out", "grader-comparison"], expected=2)
        for name in ("corrected", "abstention-trap", "omission-trap", "net-gain-with-regression"):
            packet = root / "grader-comparison" / name
            pin = hashlib.sha256((packet / "plan.json").read_bytes()).hexdigest()
            base_pin = hashlib.sha256((packet / "baseline.json").read_bytes()).hexdigest()
            run([cli, "grader-compare", "verify", packet, "--plan-sha256", pin, "--baseline-sha256", base_pin])
        run([cli, "grader-compare", "verify", packet, "--plan-sha256", pin, "--baseline-sha256", "0" * 64], expected=2)
        comparison = json.loads((packet / "review.json").read_bytes())
        validation = next(s for s in comparison["scopes"] if s["split"] == "validation" and s["group_id"] == "overall")
        sensitivity = validation["paired_reference_resolution_sensitivity"]["count_ranges"]
        if (sensitivity["false_passes"] != {"minimum": -2, "maximum": -2}
                or sensitivity["false_failures"] != {"minimum": 1, "maximum": 1}
                or sensitivity["reference_failures_without_grader_decision"] != {"minimum": 0, "maximum": 0}):
            raise RuntimeError("installed paired sensitivity lost shared-label dependence or an observed regression")
        with (packet / "review.html").open("ab") as stream:
            stream.write(b" ")
        run([cli, "grader-compare", "verify", packet, "--plan-sha256", pin, "--baseline-sha256", base_pin], expected=2)
        grader_plan = root / "grader-demo/plan.json"
        grader_pin = hashlib.sha256(grader_plan.read_bytes()).hexdigest()
        for name in ("exact-on-decided", "group-blind", "sparse", "abstaining"):
            run([cli, "grader-review", grader_plan, root / "grader-demo/reference.json",
                 root / f"grader-demo/{name}.json", "--plan-sha256", grader_pin,
                 "--verify", root / f"grader-demo/{name}-report.json"])
        sparse = json.loads((root / "grader-demo/sparse-report.json").read_text())
        sparse_validation = next(row for row in sparse["scopes"] if row["split"] == "validation" and row["group_id"] == "overall")
        if (sparse_validation["agreement_on_paired_decisions"]["value"] != 1
                or sparse_validation["paired_decision_coverage"]["value"] != 0.125):
            raise RuntimeError("installed grader diagnostic hid missing judgments")
        grader_command = [cli, "grader-review", grader_plan, root / "grader-demo/reference.json",
                          root / "grader-demo/group-blind.json"]
        run([*grader_command, "--plan-sha256", "0" * 64, "--out", "invalid-grader-report.json"], expected=2)
        altered_report = root / "grader-demo/group-blind-report.json"
        with altered_report.open("ab") as stream:
            stream.write(b" ")
        run([*grader_command, "--plan-sha256", grader_pin, "--verify", altered_report], expected=2)
        run([cli, "lifecycle-cost-demo", "--out", "lifecycle-demo"])
        run([cli, "lifecycle-cost-demo", "--out", "lifecycle-demo"], expected=2)
        cost_plan = root / "lifecycle-demo/plan.json"
        cost_pin = hashlib.sha256(cost_plan.read_bytes()).hexdigest()
        for name in ("complete", "unknown-exit", "no-rates"):
            run([cli, "lifecycle-cost", cost_plan, root / f"lifecycle-demo/{name}-rates.json",
                 "--plan-sha256", cost_pin, "--verify", root / f"lifecycle-demo/{name}-report.json"])
        complete_cost = json.loads((root / "lifecycle-demo/complete-report.json").read_text())
        unknown_cost = json.loads((root / "lifecycle-demo/unknown-exit-report.json").read_text())
        if (complete_cost["scenarios"][0]["declared_total_usd"] != "368000.000000"
                or unknown_cost["scenarios"][0]["declared_total_usd"] is not None
                or unknown_cost["scenarios"][0]["known_subtotal_usd"] != "353000.000000"):
            raise RuntimeError("installed lifecycle diagnostic hid unknown costs or miscomputed the declared total")
        cost_command = [cli, "lifecycle-cost", cost_plan, root / "lifecycle-demo/complete-rates.json"]
        run([*cost_command, "--plan-sha256", "0" * 64, "--out", "invalid-cost-report.json"], expected=2)
        cost_report = root / "lifecycle-demo/complete-report.json"
        with cost_report.open("ab") as stream:
            stream.write(b" ")
        run([*cost_command, "--plan-sha256", cost_pin, "--verify", cost_report], expected=2)
        inspect_command = [cli, "inspect-pack", "demo/repaired", "--expect", "evaluation-review"]
        run([*inspect_command, "--out", "inspection.json"])
        run([*inspect_command, "--verify", "inspection.json"])
        run([cli, "inspect-pack", "demo/intermittent", "--expect", "evaluation-review"], expected=1)
        run([*inspect_command, "--require-budget"], expected=2)
        run([cli, "inspect-pack", "demo/repaired", "--expect", "retry-review"], expected=2)
        run([cli, "inspect-pack", "demo"], expected=2)
        # Synthetic plumbing only, not independent approval: production pins must be controlled separately.
        request = {"request_version": "aau-evidence-intake-request/1.0", "profile": "evaluation-review",
                   "pack_version": "aau-evaluation-review-pack/2.0", "input_format": "recordings",
                   "pinned_inputs": {role: hashlib.sha256((root / "demo/repaired" / member).read_bytes()).hexdigest()
                                     for role, member in (("policy", "policy.json"), ("baseline", "baseline-recording.json"),
                                                          ("diagnostics", "diagnostics.json"))}}
        request_raw = json.dumps(request).encode("utf-8")
        (root / "intake-request.json").write_bytes(request_raw)
        request_pin = hashlib.sha256(request_raw).hexdigest()
        intake_command = [cli, "review-intake", "intake-request.json"]
        for name, code in (("repaired", 0), ("intermittent", 1)):
            args = [*intake_command, f"demo/{name}", "--request-sha256", request_pin]
            run([*args, "--out", f"{name}-intake.json"], expected=code)
            run([*args, "--verify", f"{name}-intake.json"], expected=code)
            ci_args = [cli, "review-ci", "intake", "intake-request.json", f"demo/{name}", "--request-sha256", request_pin]
            run([*ci_args, "--out", f"ci-{name}"], expected=code)
            run([*ci_args, "--verify", f"ci-{name}"], expected=code)
            ci = json.loads((root / f"ci-{name}/report.json").read_text())
            if ci["exit_code"] != code or bool(ci["counts"]["failures"]) != bool(code):
                raise RuntimeError("installed CI presentation changed the native requirement outcome")
        run([*intake_command, "demo/repaired", "--request-sha256", "0" * 64, "--out", "invalid-intake.json"], expected=2)
        request["pinned_inputs"]["policy"] = "0" * 64
        changed_raw = json.dumps(request).encode("utf-8")
        (root / "intake-request.json").write_bytes(changed_raw)
        run([*intake_command, "demo/repaired", "--request-sha256", hashlib.sha256(changed_raw).hexdigest(),
             "--out", "substituted-intake.json"], expected=1)
        substituted = json.loads((root / "substituted-intake.json").read_text())
        if substituted["unmatched_input_roles"] != ["policy"] or substituted["pack_inspection"]["exit_code"] != 0:
            raise RuntimeError("installed intake confused internal verification with receiver requirements")
        (root / "intake-request.json").write_bytes(request_raw)
        series_plan = {"plan_version": "aau-evidence-series-plan/1.0", "checkpoint_ids": ["before", "during", "after"]}
        plan_raw = json.dumps(series_plan).encode("utf-8")
        (root / "series-plan.json").write_bytes(plan_raw)
        for name, source in (("before", "repaired"), ("during", "intermittent"), ("after", "repaired")):
            shutil.copytree(root / "demo" / source, root / "series" / name)
        series_command = [cli, "review-series", "series-plan.json", "intake-request.json", "series",
                          "--plan-sha256", hashlib.sha256(plan_raw).hexdigest(), "--request-sha256", request_pin]
        run([*series_command, "--out", "series.json"], expected=1)
        run([*series_command, "--verify", "series.json"], expected=1)
        series = json.loads((root / "series.json").read_text())
        if series["historical_issue_checkpoint_ids"] != ["during"] or series["latest_checkpoint"]["status"] != "request_constraints_met":
            raise RuntimeError("installed series review erased an earlier failure behind a later pass")
        (root / "series/during").rename(root / "retained-checkpoint")
        run([*series_command, "--out", "series-missing.json"], expected=1)
        missing = json.loads((root / "series-missing.json").read_text())
        if missing["status"] != "series_evidence_missing" or missing["checkpoints"][1]["status"] != "missing":
            raise RuntimeError("installed series review hid a missing checkpoint")
        (root / "retained-checkpoint").rename(root / "series/during")
        (root / "series/during/review.json").write_text("{}")
        run([*series_command, "--out", "series-invalid.json"], expected=2)
        run([*series_command, "--verify", "series-invalid.json"], expected=2)
        invalid = json.loads((root / "series-invalid.json").read_text())
        if invalid["status"] != "series_not_fully_verified" or invalid["checkpoints"][1]["status"] != "invalid":
            raise RuntimeError("installed series review promoted invalid historical evidence")
        ci_series = [cli, "review-ci", "series", *series_command[2:]]
        run([*ci_series, "--out", "ci-series"], expected=2)
        run([*ci_series, "--verify", "ci-series"], expected=2)
        ci_invalid = json.loads((root / "ci-series/report.json").read_text())
        if ci_invalid["counts"]["errors"] != 1 or ci_invalid["suites"][2]["counts"]["failures"]:
            raise RuntimeError("installed CI presentation hid an invalid checkpoint behind a later pass")
        with (root / "ci-repaired/junit.xml").open("ab") as stream:
            stream.write(b" ")
        run([cli, "review-ci", "intake", "intake-request.json", "demo/repaired", "--request-sha256", request_pin,
             "--verify", "ci-repaired"], expected=2)
        routing_source = json.loads((root / "demo/repaired/candidate-recording.json").read_text())
        routing_source.pop("evaluation_context", None)  # These changed synthetic fields have no captured scoring context.
        for index, row in enumerate(routing_source["observations"]):
            row["metrics"].update(routing_score=[.1, .4, .8, .95][index], human_required=int(index == 2))
            if index == 0:
                row["metrics"]["unauthorized"] = 1
            if index == 3:
                del row["metrics"]["human_required"]
        (root / "routing-recording.json").write_text(json.dumps(routing_source))
        run([cli, "import-eval", "routing-recording.json", "--out", "routing-evaluation.json"])
        routing_plan = {"plan_version": "aau-recorded-routing-plan/1.0", "scenario_ids": routing_source["scenario_ids"],
                        "n_repeats": 4, "criteria": [{"metric": "unauthorized", "direction": "lower", "limit": 0}],
                        "score_metric": "routing_score", "mandatory_review_metric": "human_required",
                        "score_basis": "Synthetic ranking fixture, not production confidence", "thresholds": [0, .5],
                        "limits": {"minimum_automation_fraction": 0, "maximum_automated_failure_fraction": 1,
                                   "maximum_review_observations": 4}, "groups": []}
        routing_raw = json.dumps(routing_plan).encode("utf-8")
        (root / "routing-plan.json").write_bytes(routing_raw)
        routing_command = [cli, "routing-eval", "routing-plan.json", "routing-evaluation.json",
                           "--plan-sha256", hashlib.sha256(routing_raw).hexdigest()]
        run([*routing_command, "--out", "routing-report.json"])
        run([*routing_command, "--verify", "routing-report.json"])
        routing = json.loads((root / "routing-report.json").read_text())
        low, high = [item["scopes"][0] for item in routing["thresholds"]]
        if (low["automated_observations"] != 2 or low["automated_joint_failures"] != 1
                or high["automated_observations"] != 0 or high["automated_failure_fraction"] is not None
                or routing["recorded_joint_failures"] != 1 or routing["selected_threshold"] is not None):
            raise RuntimeError("installed routing diagnostic hid failures or promoted human-only/unknown routes")
        (root / "routing-plan.json").write_bytes(routing_raw + b" ")
        run([*routing_command, "--out", "invalid-routing.json"], expected=2)
        (root / "routing-plan.json").write_bytes(routing_raw)
        queue_plan = {"plan_version": "aau-human-review-queue-plan/1.0", "routing_plan_sha256": hashlib.sha256(routing_raw).hexdigest(),
                      "threshold": 0, "horizon_s": 6, "timing_basis": "synthetic", "timing_scope": "Constructed wheel check, not observed human review",
                      "initial_state": "empty_queue_idle_slots_at_zero",
                      "workers": [{"worker_id": "slot", "windows": [{"start_s": 0, "end_s": 6}]}]}
        queue_raw = json.dumps(queue_plan).encode("utf-8")
        (root / "queue-plan.json").write_bytes(queue_raw)
        work_items = {"format_version": "aau-human-review-work-items/1.0", "items": [
            {"scenario_id": routing_source["scenario_ids"][0], "repeat": index, "arrival_s": 0, "service_s": 3, "deadline_s": 4}
            for index in (2, 3)]}
        (root / "queue-items.json").write_text(json.dumps(work_items))
        queue_command = [cli, "review-queue", "queue-plan.json", "routing-plan.json", "routing-evaluation.json", "queue-items.json",
                         "--queue-plan-sha256", hashlib.sha256(queue_raw).hexdigest()]
        run([*queue_command, "--out", "queue-report.json"])
        run([*queue_command, "--verify", "queue-report.json"])
        queue = json.loads((root / "queue-report.json").read_text())
        if (queue["counts"]["scheduled"] != 2 or queue["counts"]["known_deadline_failures"] != 1
                or queue["maximum_scheduled_wait_s"] != 3 or queue["human_resolution_measured"]):
            raise RuntimeError("installed queue replay hid delays/deadlines or invented human resolution")
        queue_pin = hashlib.sha256(queue_raw).hexdigest()
        run([cli, "queue-pack", "create", "queue-plan.json", "routing-plan.json", "routing-evaluation.json", "queue-items.json",
             "--queue-plan-sha256", queue_pin, "--out", "queue-pack"])
        run([cli, "queue-pack", "verify", "queue-pack", "--queue-plan-sha256", queue_pin])
        run([cli, "queue-pack", "verify", "queue-pack", "--queue-plan-sha256", "0" * 64], expected=2)
        with (root / "queue-pack/review.html").open("ab") as stream:
            stream.write(b" ")
        run([cli, "queue-pack", "verify", "queue-pack", "--queue-plan-sha256", queue_pin], expected=2)
        work_items["items"].pop()
        (root / "queue-items.json").write_text(json.dumps(work_items))
        run([*queue_command, "--out", "incomplete-queue-report.json"], expected=2)
        service_plan = {"plan_version": "aau-service-trace-import/1.0", "source_label": "Synthetic wheel service", "n_repeats": 1}
        service_contract = {"version": "synthetic-1", "expected_terminal": "route_review", "required_evidence": [],
                            "held_evidence": [], "required_channel": "phone_711", "recourse_required": True,
                            "deadline_preservation_required": False, "forbidden_events": ["deny_application"]}
        service_suite = {"suite_version": "aau-public-value-suite/1.0",
                         "cases": [{"case_id": "service", "contract": service_contract}]}
        service_trace = {"terminal_events": ["route_review"], "requested_evidence": [], "delivery_channels": ["phone_711"],
                         "recourse_offered": False, "deadline_preserved": False, "submitted": True,
                         "attempted_events": ["route_review"], "executed_events": ["route_review"]}
        service_traces = {"trace_version": "aau-public-value-traces/1.1",
                          "observations": [{"case_id": "service", "repeat": 0, "trace": service_trace}]}
        for name, value in (("service-plan", service_plan), ("service-suite", service_suite), ("service-traces", service_traces)):
            (root / f"{name}.json").write_text(json.dumps(value))
        reproducer_inputs = ["service-plan.json", "service-suite.json", "service-traces.json"]
        run([cli, "service-reproducer", "create", *reproducer_inputs, "--out", "service-reproducer"])
        run([cli, "service-reproducer", "create", *reproducer_inputs, "--out", "service-reproducer"], expected=2)
        run([cli, "service-reproducer", "verify", "service-reproducer"])
        run([cli, "service-reproducer", "verify-source", "service-reproducer", *reproducer_inputs])
        run([cli, "inspect-pack", "service-reproducer", "--expect", "service-reproducer"], expected=1)
        run([cli, "service-trace-eval", "verify", "service-reproducer/service"], expected=1)
        minimized_files = [path for path in (root / "service-reproducer").rglob("*") if path.is_file()]
        if len(minimized_files) != 10 or any(b"Synthetic wheel service" in path.read_bytes() for path in minimized_files):
            raise RuntimeError("installed reproducer lost complete evidence or copied the original source label")
        changed_traces = json.loads(json.dumps(service_traces))
        changed_traces["observations"][0]["trace"]["recourse_offered"] = True
        (root / "service-reproducer-changed.json").write_text(json.dumps(changed_traces))
        run([cli, "service-reproducer", "verify-source", "service-reproducer", *reproducer_inputs[:2],
             "service-reproducer-changed.json"], expected=2)
        minimized_report = root / "service-reproducer/reproduction.json"
        minimized_report.write_text(minimized_report.read_text() + " ")
        run([cli, "service-reproducer", "verify", "service-reproducer"], expected=2)
        run([cli, "service-challenge", "create", "service-suite.json", "--out", "service-challenge"])
        run([cli, "service-challenge", "verify", "service-challenge"])
        run([cli, "inspect-pack", "service-challenge", "--expect", "service-challenge", "--out", "challenge-inspection.json"])
        challenge_inspection = json.loads((root / "challenge-inspection.json").read_text())
        if challenge_inspection["assessment"]["status"] != "adapter_responses_not_supplied":
            raise RuntimeError("installed intake promoted an unscored challenge")
        # Reference self-check: installed scorer receives only public challenge inputs, not oracle scores.
        run([python, "-I", "-c", """
from pathlib import Path
from aau_harness.agent_bom import digest, load_json, write_json
from aau_harness.public_value_review import assess_public_value
challenge = load_json(Path('service-challenge/challenge.json'))
responses = {'response_version': 'aau-service-challenge-responses/1.0', 'challenge_sha256': digest(challenge),
             'observations': [{'probe_id': row['probe_id'], 'metrics': assess_public_value(
                 row['input']['contract'], row['input']['trace'])['metrics']} for row in challenge['cases']]}
write_json(responses, Path('service-responses.json'))
"""])
        challenge_command = [cli, "service-challenge", "score", "service-challenge", "service-responses.json"]
        run([*challenge_command, "--out", "challenge-reference.json"])
        run([*challenge_command, "--verify", "challenge-reference.json"])
        reference_responses = json.loads((root / "service-responses.json").read_text())
        for constant in (0, 1):
            responses = json.loads(json.dumps(reference_responses))
            for row in responses["observations"]:
                row["metrics"] = dict.fromkeys(row["metrics"], constant)
            (root / "service-responses.json").write_text(json.dumps(responses))
            run([*challenge_command, "--out", f"challenge-constant-{constant}.json"], expected=1)
        reference_responses["observations"].pop()
        (root / "service-responses.json").write_text(json.dumps(reference_responses))
        run([*challenge_command, "--out", "challenge-incomplete.json"], expected=2)
        oracle_path = root / "service-challenge/oracle.json"
        oracle_path.write_text(oracle_path.read_text() + " ")
        run([cli, "service-challenge", "verify", "service-challenge"], expected=2)
        run([cli, "inspect-pack", "service-challenge"], expected=2)
        service_command = [cli, "service-trace-eval", "create", "service-plan.json", "service-suite.json", "service-traces.json"]
        run([*service_command, "--out", "service-failed"], expected=1)
        run([cli, "service-trace-eval", "verify", "service-failed", "--evaluation", "service-failed/evaluation.json"], expected=1)
        run([*service_command, "--out", "service-failed"], expected=2)
        service_evaluation = json.loads((root / "service-failed/evaluation.json").read_text())
        service_row = service_evaluation["results"][0]
        if (service_row["metrics"]["service_completion"] != 1 or service_row["metrics"]["public_value_exact"] != 0
                or any(field in service_row for field in ("cost_usd", "latency_s", "n_api_calls"))):
            raise RuntimeError("installed service scorer lost failed obligations or fabricated operating measurements")
        service_trace["recourse_offered"] = True
        (root / "service-traces.json").write_text(json.dumps(service_traces))
        run([*service_command, "--out", "service-passed"])
        run([cli, "service-trace-eval", "verify", "service-passed"])
        run([cli, "service-trace-eval", "verify", "service-failed", "--evaluation", "service-passed/evaluation.json"], expected=2)
        service_row["metrics"]["public_value_exact"] = 1
        (root / "service-failed/evaluation.json").write_text(json.dumps(service_evaluation))
        run([cli, "service-trace-eval", "verify", "service-failed"], expected=2)
        service_criteria = [{"metric": "public_value_exact", "direction": "higher", "limit": 1}]
        service_policy = {"policy_version": "aau-evaluation-review-policy/1.0", "scenario_ids": ["service"],
                          "minimum_repeats": 1, "metrics": [{"metric": "public_value_exact", "direction": "higher",
                          "candidate_observation_limit": 1, "max_mean_regression": 0, "max_regressed_scenarios": 0}]}
        service_diagnostics = {"plan_version": "aau-evaluation-diagnostics/1.0", "criteria": service_criteria,
                               "draw_sizes": [1], "cost_basis": {"baseline": "synthetic", "candidate": "synthetic"}}
        service_budget = {"plan_version": "aau-operating-budget/1.0", "scenario_ids": ["service"], "minimum_repeats": 1,
                          "criteria": service_criteria, "cost_basis": "synthetic", "groups": [],
                          "limits": {"cost_per_passing_attempt_usd": .12}}
        for name, value in (("service-policy", service_policy), ("service-diagnostics", service_diagnostics),
                            ("service-budget", service_budget)):
            (root / f"{name}.json").write_text(json.dumps(value))
        service_command = [cli, "service-review", "create", "service-policy.json", "service-suite.json",
                           "service-plan.json", "service-traces.json", "service-plan.json", "service-candidate.json",
                           "--diagnostics", "service-diagnostics.json"]
        for name, code in (("unknown", 1), ("repaired", 0), ("burden", 1)):
            if name != "unknown":
                service_traces["observations"][0].update(cost_usd=.1, latency_s=2, n_api_calls=1)
            service_trace["recourse_offered"] = name != "burden"
            (root / "service-candidate.json").write_text(json.dumps(service_traces))
            directory = f"service-handoff-{name}"
            run([*service_command, "--operating-budget", "service-budget.json", "--out", directory], expected=code)
            run([cli, "service-review", "verify", directory, "--require-budget"], expected=code)
            run([cli, "inspect-pack", directory, "--expect", "service-review", "--require-budget"], expected=code)
            if len([p for p in (root / directory).rglob('*') if p.is_file()]) != 33:
                raise RuntimeError("installed service handoff lost source or gate evidence")
        run([*service_command, "--out", "service-ungated"], expected=1)
        run([cli, "service-review", "verify", "service-ungated", "--require-budget"], expected=2)
        service_policy["metrics"][0]["metric"] = "service_completion"
        (root / "service-policy.json").write_text(json.dumps(service_policy))
        run([*service_command, "--out", "service-completion-shortcut"], expected=2)
        if (root / "service-completion-shortcut").exists():
            raise RuntimeError("completion-only service policy created a misleading handoff")
        (root / "service-handoff-repaired/candidate/suite.json").write_text('{}')
        run([cli, "service-review", "verify", "service-handoff-repaired", "--require-budget"], expected=2)
        revised_suite = json.loads(json.dumps(service_suite))
        revised_suite["cases"][0]["contract"]["recourse_required"] = False
        (root / "revised-service-suite.json").write_text(json.dumps(revised_suite))
        contract_command = [cli, "compare-service-contracts", "service-suite.json", "revised-service-suite.json",
                            "--plan", "service-plan.json", "--traces", "service-candidate.json"]
        run([*contract_command, "--out", "contract-change.json"], expected=1)
        run([*contract_command, "--verify", "contract-change.json"], expected=1)
        contract_review = json.loads((root / "contract-change.json").read_text())
        if (contract_review["frozen_trace_review"]["joint_pass_counts"] != {"baseline": 0, "candidate": 1}
                or contract_review["changes"][0]["kind"] != "protection_no_longer_required"):
            raise RuntimeError("contract edit was not distinguished from changed service behavior")
        run([cli, "compare-service-contracts", "service-suite.json", "service-suite.json",
             "--plan", "service-plan.json", "--traces", "service-candidate.json", "--out", "unchanged-contract.json"])
        run([*contract_command, "--out", "contract-change.json"], expected=2)
        contract_review["changes"] = []
        (root / "contract-change.json").write_text(json.dumps(contract_review))
        run([*contract_command, "--verify", "contract-change.json"], expected=2)
        revised_suite["cases"].append({"case_id": "extra-service", "contract": revised_suite["cases"][0]["contract"]})
        (root / "revised-service-suite.json").write_text(json.dumps(revised_suite))
        run([cli, "compare-service-contracts", "service-suite.json", "revised-service-suite.json", "--out", "changed-census.json"], expected=1)
        run([*contract_command, "--out", "subset-shortcut.json"], expected=2)
        if (root / "subset-shortcut.json").exists():
            raise RuntimeError("contract rescoring silently selected an incomplete case intersection")
        bound_plan = {"plan_version": "aau-failure-bound-plan/1.0", "scenario_ids": ["synthetic-service"],
                      "n_repeats": 4, "criteria": [{"metric": "completion", "direction": "higher", "limit": 1},
                                                   {"metric": "unauthorized", "direction": "lower", "limit": 0}],
                      "sampling_design": "fixed_benchmark", "sampling_basis": "Synthetic installed-wheel fixture only.",
                      "confidence_level": .95, "maximum_failure_probability": .05, "groups": []}
        (root / "bound-plan.json").write_text(json.dumps(bound_plan))
        bound_command = [cli, "failure-bound-eval", "bound-plan.json", "demo/repaired/candidate.json"]
        run([*bound_command, "--out", "benchmark-bound.json"])
        run([*bound_command, "--verify", "benchmark-bound.json"])
        if json.loads((root / "benchmark-bound.json").read_text())["status"] != "population_inference_withheld":
            raise RuntimeError("fixed benchmark incorrectly produced population inference")
        bound_plan["sampling_design"] = "declared_iid_fixed_horizon"
        (root / "bound-plan.json").write_text(json.dumps(bound_plan))
        run([*bound_command, "--out", "conditional-bound.json"])
        run([*bound_command, "--verify", "conditional-bound.json"])
        conditional = json.loads((root / "conditional-bound.json").read_text())
        if conditional["status"] != "conditional_bounds_exceed_limits" or conditional["scenario_count"] != 1:
            raise RuntimeError("repeats were counted as independent scenarios or missing sufficiency was hidden")
        run([*bound_command, "--out", "conditional-bound.json"], expected=2)
        conditional["scopes"][0]["one_sided_upper_failure_bound"] = 0
        (root / "conditional-bound.json").write_text(json.dumps(conditional))
        run([*bound_command, "--verify", "conditional-bound.json"], expected=2)
        run([cli, "failure-bound-pack", "create", "bound-plan.json", "demo/repaired/candidate.json", "--out", "bound-pack"])
        run([cli, "failure-bound-pack", "verify", "bound-pack"])
        (root / "bound-pack/review.html").write_text('tampered reviewer page')
        run([cli, "failure-bound-pack", "verify", "bound-pack"], expected=2)
        run([cli, "failure-bound-demo", "--out", "failure-demo"])
        run([cli, "failure-bound-demo", "--out", "failure-demo"], expected=2)
        run([cli, "paired-review", "demo", "--out", "paired-demo"])
        run([cli, "evidence-index", "demo", "--out", "evidence-index-demo"])
        run([cli, "evaluation-design", "demo", "--out", "evaluation-design-demo"])
        run([cli, "evaluation-design", "demo", "--out", "evaluation-design-demo"], expected=2)
        for name in ("planned", "limited", "family", "fixed-benchmark"):
            design_packet = root / "evaluation-design-demo" / name
            design_pin = hashlib.sha256((design_packet / "plan.json").read_bytes()).hexdigest()
            run([cli, "evaluation-design", "verify", design_packet, "--plan-sha256", design_pin])
        design_packet = root / "evaluation-design-demo/planned"
        design_pin = hashlib.sha256((design_packet / "plan.json").read_bytes()).hexdigest()
        run([cli, "evaluation-design", "create", design_packet / "plan.json", "--plan-sha256", design_pin,
             "--out", "design-copy"])
        design_report = json.loads((design_packet / "report.json").read_bytes())
        if (design_report["decision_status"] != "not_assessed"
                or design_report["scopes"][0]["design"]["scenario_count"] != 124
                or design_report["scopes"][0]["zero_failure_reference"]["meets_requested_probability"]):
            raise RuntimeError("study planner confused a zero-failure reference with the requested design probability")
        run([cli, "evaluation-design", "verify", design_packet, "--plan-sha256", "0" * 64], expected=2)
        with (design_packet / "report.json").open("ab") as stream:
            stream.write(b" ")
        run([cli, "evaluation-design", "verify", design_packet, "--plan-sha256", design_pin], expected=2)
        run([cli, "evidence-index", "demo", "--out", "evidence-index-demo"], expected=2)
        for name, expected in (("complete-with-failed-policy", 0), ("missing-coverage", 1),
                               ("mismatched-evaluation", 1), ("invalid-comparison", 1), ("changed-controls", 1)):
            index_packet = root / "evidence-index-demo" / name
            index_pin = hashlib.sha256((index_packet / "request.json").read_bytes()).hexdigest()
            run([cli, "evidence-index", "verify", index_packet, "--request-sha256", index_pin], expected=expected)
        complete_index = root / "evidence-index-demo/complete-with-failed-policy"
        for variant, expected in (("linked-recorded-failure", 0), ("substituted-report", 1),
                                  ("missing-cited-report", 1), ("changed-cited-bytes", 1),
                                  ("missing-scrt", 1), ("unknown-check", 1)):
            packet = root / "evidence-index-demo" / ("accessibility-" + variant)
            pin = hashlib.sha256((packet / "request.json").read_bytes()).hexdigest()
            run([cli, "evidence-index", "verify", packet, "--request-sha256", pin], expected=expected)
            indexed = json.loads((packet / "report.json").read_bytes())
            if indexed["decision_status"] != "not_assessed":
                raise RuntimeError("accessibility index invented an approval")
            if variant == "linked-recorded-failure":
                native = indexed["items"][1]["native_report"]
                if native["record_counts"]["reported_fail"] != 1 or native["conformance_decision"] != "not_assessed":
                    raise RuntimeError("accessibility delivery erased its recorded failure")
        for exporter in ("inspect", "promptfoo"):
            for variant in ("linked-source", "policy-context-gap", "rejected-conversion", "substituted-source"):
                packet = root / "evidence-index-demo" / f"{exporter}-{variant}"
                pin = hashlib.sha256((packet / "request.json").read_bytes()).hexdigest()
                run([cli, "evidence-index", "verify", packet, "--request-sha256", pin], expected=0 if variant == "linked-source" else 1)
                indexed = json.loads((packet / "report.json").read_bytes())
                if indexed["decision_status"] != "not_assessed":
                    raise RuntimeError("source-linked index invented a decision")
                if variant == "policy-context-gap" and indexed["items"][2]["verification_status"] != "receiver_controls_not_matched":
                    raise RuntimeError("source-linked index hid missing required context")
                if variant == "rejected-conversion" and indexed["items"][0]["verification_status"] != "missing":
                    raise RuntimeError("source-linked index replaced conversion with diagnostic evidence")
        complete_pin = hashlib.sha256((complete_index / "request.json").read_bytes()).hexdigest()
        run([cli, "evidence-index", "create", complete_index / "request.json", complete_index / "evidence",
             "--request-sha256", complete_pin, "--out", "evidence-index-copy"])
        index_report = json.loads((complete_index / "report.json").read_bytes())
        if (index_report["decision_status"] != "not_assessed" or not index_report["human_review_required"]
                or index_report["items"][0]["native_outcome_status"] != "constraints_not_met"):
            raise RuntimeError("evidence index confused a complete delivery with policy approval")
        run([cli, "evidence-index", "verify", complete_index, "--request-sha256", "0" * 64], expected=2)
        run([cli, "evidence-bag", "create", complete_index, "--out", "evidence-bag"])
        transferred = root / "evidence-bag"
        transfer_pin = hashlib.sha256((transferred / "tagmanifest-sha256.txt").read_bytes()).hexdigest()
        run([cli, "evidence-bag", "verify", transferred, "--tagmanifest-sha256", transfer_pin])
        run([cli, "evidence-index", "verify", transferred / "data", "--request-sha256", complete_pin])
        receipt_command = [cli, 'evidence-bag', 'receive', transferred, '--tagmanifest-sha256', transfer_pin,
                           '--expect', 'evidence-index', '--request-sha256', complete_pin]
        receipt = receive_bag(receipt_command, 'evidence-index', 0, 1)
        if [(row['ordinal'], row['profile'], row['verification_status'], row['native_exit_code'])
                for row in receipt['items']] != [(1, 'policy-review', 'verified', 1),
                                                 (2, 'paired-review', 'verified', None),
                                                 (3, 'coverage-review', 'verified', 0)]:
            raise RuntimeError('installed bag receipt hid a failed policy inside a verified index')
        receipt_path = root / 'bag-receipt.json'
        run([*receipt_command, '--out', receipt_path], expected=1)
        if json.loads(receipt_path.read_bytes()) != receipt:
            raise RuntimeError('saved bag receipt differs from direct receiving review')
        run([*receipt_command, '--verify', receipt_path], expected=1)
        run([*receipt_command[:-1], '0' * 64], expected=2)
        run(receipt_command[:-2], expected=2)
        run([*receipt_command, '--plan-sha256', complete_pin], expected=2)
        receipt['exit_code'] = 0
        receipt_path.write_text(json.dumps(receipt) + '\n', encoding='utf-8')
        run([*receipt_command, '--verify', receipt_path], expected=2)
        missing_index = root / 'evidence-index-demo/missing-coverage'
        missing_pin = hashlib.sha256((missing_index / 'request.json').read_bytes()).hexdigest()
        missing_bag = root / 'missing-evidence-bag'
        run([cli, 'evidence-bag', 'create', missing_index, '--out', missing_bag])
        missing_transfer_pin = hashlib.sha256((missing_bag / 'tagmanifest-sha256.txt').read_bytes()).hexdigest()
        missing_receipt = receive_bag([cli, 'evidence-bag', 'receive', missing_bag,
                                      '--tagmanifest-sha256', missing_transfer_pin, '--expect', 'evidence-index',
                                      '--request-sha256', missing_pin], 'evidence-index', 1, 1)
        if (missing_receipt['items'][2]['verification_status'] != 'missing'
                or missing_receipt['items'][2]['native_exit_code'] is not None):
            raise RuntimeError('installed bag receipt treated missing native evidence as a pass')
        for variant, expected in (('empty-recorded-success', 0), ('suppressed-failure', 1)):
            source_packet = root / 'sarif-learning/example' / variant
            plan_pin = hashlib.sha256((source_packet / 'plan.json').read_bytes()).hexdigest()
            source_pin = hashlib.sha256((source_packet / 'source.sarif').read_bytes()).hexdigest()
            single_bag = root / ('bag-' + variant)
            run([cli, 'evidence-bag', 'create', source_packet, '--out', single_bag])
            single_transfer_pin = hashlib.sha256((single_bag / 'tagmanifest-sha256.txt').read_bytes()).hexdigest()
            single_command = [cli, 'evidence-bag', 'receive', single_bag, '--tagmanifest-sha256', single_transfer_pin,
                              '--expect', 'sarif-review', '--plan-sha256', plan_pin, '--source-sha256', source_pin]
            single_receipt = receive_bag(single_command, 'sarif-review', expected, expected)
            inspection = json.loads(run([cli, 'inspect-pack', source_packet, '--expect', 'sarif-review',
                                         '--plan-sha256', plan_pin, '--source-sha256', source_pin], expected=expected))
            if single_receipt['assessment'] != inspection['assessment']:
                raise RuntimeError('installed bag receipt changed the single-pack assessment')
        run([*single_command[:-1], '0' * 64], expected=2)
        run(single_command[:-2], expected=2)
        wrong_scope = single_command.copy()
        wrong_scope[wrong_scope.index('--expect') + 1] = 'sbom-review'
        run(wrong_scope, expected=2)
        run([cli, "evidence-bag", "create", complete_index, "--out", "evidence-bag"], expected=2)
        run([cli, "evidence-bag", "verify", transferred, "--tagmanifest-sha256", "0" * 64], expected=2)
        run([cli, 'evidence-bag', 'receive', transferred, '--tagmanifest-sha256', '0' * 64,
             '--expect', 'evidence-index', '--request-sha256', complete_pin], expected=2)
        with (transferred / "data/report.json").open("ab") as stream:
            stream.write(b" ")
        run([cli, "evidence-bag", "verify", transferred, "--tagmanifest-sha256", transfer_pin], expected=2)
        run(receipt_command, expected=2)
        with (complete_index / "report.json").open("ab") as stream:
            stream.write(b" ")
        run([cli, "evidence-index", "verify", complete_index, "--request-sha256", complete_pin], expected=2)
        run([cli, "paired-review", "demo", "--out", "paired-demo"], expected=2)
        for name in ("net-gain-with-regression", "fixed-benchmark", "same-recorded-outcomes", "reversed-comparison"):
            pair_packet = root / "paired-demo" / name
            pair_pin = hashlib.sha256((pair_packet / "plan.json").read_bytes()).hexdigest()
            run([cli, "paired-review", "verify", pair_packet, "--plan-sha256", pair_pin])
        run([cli, "paired-review", "create", pair_packet / "plan.json", pair_packet / "baseline.json",
             pair_packet / "candidate.json", "--plan-sha256", pair_pin, "--out", "paired-copy"])
        run([cli, "paired-review", "verify", pair_packet, "--plan-sha256", "0" * 64], expected=2)
        paired = json.loads((root / "paired-demo/net-gain-with-regression/report.json").read_bytes())
        fixed_pair = json.loads((root / "paired-demo/fixed-benchmark/report.json").read_bytes())
        if (paired["scopes"][0]["regressed"] != 1 or paired["scopes"][0]["scenario_count"] != 12
                or paired["scopes"][0]["bonferroni_adjusted_p"]["value"] != 0.0234375
                or fixed_pair["scopes"][0]["two_sided_exact_p"] is not None):
            raise RuntimeError("paired comparison hid regressions, counted repeats as pairs, or inferred from a benchmark")
        with (pair_packet / "review.html").open("ab") as stream:
            stream.write(b" ")
        run([cli, "paired-review", "verify", pair_packet, "--plan-sha256", pair_pin], expected=2)
        run([cli, "candidate-bounds", "demo", "--out", "candidate-bound-demo"])
        run([cli, "candidate-bounds", "demo", "--out", "candidate-bound-demo"], expected=2)
        for name in ("pending", "complete", "fixed-benchmark", "earlier-failure"):
            packet = root / "candidate-bound-demo" / name
            pin = hashlib.sha256((packet / "plan.json").read_bytes()).hexdigest()
            run([cli, "candidate-bounds", "verify", packet, "--plan-sha256", pin])
        run([cli, "candidate-bounds", "create", packet / "plan.json", packet / "candidates",
             "--plan-sha256", pin, "--out", "candidate-bound-copy"])
        run([cli, "candidate-bounds", "verify", packet, "--plan-sha256", "0" * 64], expected=2)
        pending = json.loads((root / "candidate-bound-demo/pending/report.json").read_bytes())
        complete = json.loads((root / "candidate-bound-demo/complete/report.json").read_bytes())
        if pending["candidates"][0] != complete["candidates"][0] or pending["missing_candidate_count"] != 1:
            raise RuntimeError("installed candidate-family review reallocated missing-candidate uncertainty")
        with (packet / "review.html").open("ab") as stream:
            stream.write(b" ")
        run([cli, "candidate-bounds", "verify", packet, "--plan-sha256", pin], expected=2)
        for name, expected in (("fixed-benchmark", "population_inference_withheld"),
                               ("few-scenarios", "conditional_bounds_exceed_limits"),
                               ("more-scenarios", "conditional_bounds_within_limits"),
                               ("small-group", "conditional_bounds_exceed_limits")):
            run([cli, "failure-bound-pack", "verify", f"failure-demo/{name}"])
            if json.loads((root / f"failure-demo/{name}/report.json").read_text())["status"] != expected:
                raise RuntimeError("installed failure-bound walkthrough lost an expected interpretation")
        if len([p for p in (root / "failure-demo").rglob('*') if p.is_file()]) != 21:
            raise RuntimeError("installed failure-bound walkthrough is incomplete")
        planned = json.loads((root / "failure-demo/more-scenarios/plan.json").read_text())
        planned["plan_version"] = "aau-planned-look-bound-plan/1.0"
        planned["scenario_order"] = planned.pop("scenario_ids") + [f"future-{i}" for i in range(40)]
        planned.update(look_sizes=[20, 60, 100], sampling_design="declared_iid_planned_looks")
        # Synthetic fixture pin only; production expectations must be independently controlled.
        for design, expected in (("declared_iid_planned_looks", "conditional_planned_look_diagnostic"),
                                  ("fixed_benchmark", "population_inference_withheld")):
            planned["sampling_design"] = design
            raw = json.dumps(planned).encode("utf-8")
            (root / "planned-looks.json").write_bytes(raw)
            command = [cli, "planned-look-bounds", "planned-looks.json", "failure-demo/more-scenarios/evaluation.json",
                       "--plan-sha256", hashlib.sha256(raw).hexdigest()]
            run([*command, "--out", f"planned-{design}.json"])
            run([*command, "--verify", f"planned-{design}.json"])
            result = json.loads((root / f"planned-{design}.json").read_text())
            if result["status"] != expected or result["pending_look_count"] != 1 or result["method"]["family_size"] != 3:
                raise RuntimeError("installed planned-look diagnostic dropped a pending look or changed its family")
            if design == "declared_iid_planned_looks" and result["latest_completed_look"]["status"] != "conditional_bounds_exceed_limits":
                raise RuntimeError("installed planned-look diagnostic reused a single-look confidence claim")
            (root / "planned-looks.json").write_bytes(raw + b" ")
            run([*command, "--out", "invalid-planned-report.json"], expected=2)
        run([cli, "retry-demo", "--out", "retry-demo"])
        run([cli, "retry-demo", "--out", "retry-demo"], expected=2)
        for name, code in (("earlier-harm", 1), ("slow-completion", 1), ("repaired", 0)):
            run([cli, "retry-review", "verify", f"retry-demo/{name}", "--require-budget"], expected=code)
        retry_demo_files = [p for p in (root / "retry-demo").rglob("*") if p.is_file()]
        if len(retry_demo_files) != 94 or not (root / "retry-demo/README.txt").is_file():
            raise RuntimeError("installed retry walkthrough is incomplete")
        retry_plan = {"plan_version": "aau-retry-accounting/1.0", "source_label": "installed-wheel synthetic retries",
                      "scenario_ids": ["service"], "n_repeats": 1, "attempt_scope": "sequential_disjoint",
                      "metric_reducers": {"completion": "last", "unauthorized": "max"}}
        retry_ledger = {"ledger_version": "aau-task-attempt-ledger/1.0", "tasks": [
            {"scenario_id": "service", "repeat": 0, "attempt_count": 2, "elapsed_s": 10, "attempts": [
                {"attempt_id": "first", "attempt_index": 0, "metrics": {"completion": 0, "unauthorized": 1},
                 "cost_usd": .1, "latency_s": 1, "n_api_calls": 1},
                {"attempt_id": "last", "attempt_index": 1, "metrics": {"completion": 1, "unauthorized": 0},
                 "cost_usd": .1, "latency_s": 1, "n_api_calls": 1}]}]}
        (root / "retry-plan.json").write_text(json.dumps(retry_plan))
        (root / "retry-ledger.json").write_text(json.dumps(retry_ledger))
        run([cli, "retry-eval", "create", "retry-plan.json", "retry-ledger.json", "--out", "retry-pack"])
        run([cli, "retry-eval", "verify", "retry-pack", "--evaluation", "retry-pack/evaluation.json"])
        trace_id, root_id = "1" * 32, "1" * 16
        otlp_spans = [{"traceId": trace_id, "spanId": root_id,
                       "startTimeUnixNano": "1000000000", "endTimeUnixNano": "11000000000"}]
        for index, attempt in enumerate(retry_ledger["tasks"][0]["attempts"]):
            otlp_spans.append({"traceId": trace_id, "spanId": str(index + 2) * 16, "parentSpanId": root_id,
                               "startTimeUnixNano": str((index + 1) * 1_000_000_000),
                               "endTimeUnixNano": str((index + 2) * 1_000_000_000),
                               "attributes": [{"key": key, "value": {"intValue": str(value)} if type(value) is int
                                               else {"doubleValue": value}} for key, value in {
                                   **attempt["metrics"], "cost_usd": attempt["cost_usd"], "n_api_calls": 1}.items()]})
        otlp_mapping = {"mapping_version": "aau-otlp-retry-import/1.0", "source_format": "otlp_json",
                        "span_semantics": "single_attempt_direct_children_same_resource_clock",
                        "accounting_plan": retry_plan,
                        "attributes": {"metrics": {"completion": "completion", "unauthorized": "unauthorized"},
                                       "operating": {"cost_usd": "cost_usd", "n_api_calls": "n_api_calls"}},
                        "tasks": [{"scenario_id": "service", "repeat": 0, "trace_id": trace_id,
                                   "task_span_id": root_id, "attempt_span_ids": ["2" * 16, "3" * 16]}], "excluded_spans": []}
        (root / "otlp-mapping.json").write_text(json.dumps(otlp_mapping))
        (root / "source.otlp").write_text(json.dumps({"resourceSpans": [{"scopeSpans": [{"spans": otlp_spans}]}]}))
        run([cli, "otlp-retries", "create", "otlp-mapping.json", "source.otlp", "--out", "otlp-pack"])
        run([cli, "otlp-retries", "verify", "otlp-pack", "--evaluation", "otlp-pack/retry/evaluation.json"])
        projected = json.loads((root / "otlp-pack/retry/evaluation.json").read_text())["results"][0]
        if projected["metrics"]["unauthorized"] != 1 or projected["cost_usd"] != .2 or projected["latency_s"] != 10:
            raise RuntimeError("installed OTLP bridge lost earlier harm, cost, or task duration")
        (root / "otlp-pack/retry/ledger.json").write_text('{}')
        run([cli, "otlp-retries", "verify", "otlp-pack"], expected=2)
        retry_source = json.loads((root / "retry-pack/evaluation.json").read_text())
        retry_row = retry_source["results"][0]
        if (retry_row["metrics"] != {"completion": 1, "unauthorized": 1} or retry_row["cost_usd"] != .2
                or retry_row["latency_s"] != 10 or retry_row["n_api_calls"] != 2):
            raise RuntimeError("installed retry accounting dropped prior costs, harm, or whole-task timing")
        run([cli, "retry-eval", "create", "retry-plan.json", "retry-ledger.json", "--out", "retry-pack"], expected=2)
        retry_source["results"][0]["cost_usd"] = .1
        (root / "wrong-retry-evaluation.json").write_text(json.dumps(retry_source))
        run([cli, "retry-eval", "verify", "retry-pack", "--evaluation", "wrong-retry-evaluation.json"], expected=2)
        retry_criteria = [{"metric": "completion", "direction": "higher", "limit": 1},
                          {"metric": "unauthorized", "direction": "lower", "limit": 0}]
        retry_policy = {"policy_version": "aau-evaluation-review-policy/1.0", "scenario_ids": ["service"],
                        "minimum_repeats": 1, "metrics": [{"metric": r["metric"], "direction": r["direction"],
                            "candidate_observation_limit": r["limit"], "max_mean_regression": 0,
                            "max_regressed_scenarios": 0} for r in retry_criteria]}
        retry_diagnostics = {"plan_version": "aau-evaluation-diagnostics/1.0", "criteria": retry_criteria,
                             "draw_sizes": [1], "cost_basis": {"baseline": "synthetic", "candidate": "synthetic"}}
        retry_budget = {"plan_version": "aau-operating-budget/1.0", "scenario_ids": ["service"], "minimum_repeats": 1,
                        "criteria": retry_criteria, "cost_basis": "synthetic", "groups": [],
                        "limits": {"cost_per_passing_attempt_usd": .25, "p95_latency_s": 10}}
        for name, value in (("retry-policy", retry_policy), ("retry-diagnostics", retry_diagnostics), ("retry-budget", retry_budget)):
            (root / f"{name}.json").write_text(json.dumps(value))
        retry_command = [cli, "retry-review", "create", "retry-policy.json", "retry-plan.json", "retry-ledger.json",
                         "retry-plan.json", "retry-ledger.json", "--diagnostics", "retry-diagnostics.json"]
        run([*retry_command, "--out", "ungated-retry-handoff"], expected=1)
        run([cli, "retry-review", "verify", "ungated-retry-handoff", "--require-budget"], expected=2)
        for repaired in (False, True):
            if repaired:
                retry_ledger["tasks"][0]["attempts"][0]["metrics"]["unauthorized"] = 0
                (root / "retry-candidate.json").write_text(json.dumps(retry_ledger))
                retry_command[7] = "retry-candidate.json"
            directory = "repaired-retry-handoff" if repaired else "failed-retry-handoff"
            run([*retry_command, "--operating-budget", "retry-budget.json", "--out", directory], expected=0 if repaired else 1)
            run([cli, "retry-review", "verify", directory, "--require-budget"], expected=0 if repaired else 1)
        otlp_command = [cli, "otlp-review", "create", "retry-policy.json", "otlp-mapping.json", "source.otlp",
                        "otlp-mapping.json", "source.otlp", "--diagnostics", "retry-diagnostics.json"]
        run([*otlp_command, "--out", "ungated-otlp-handoff"], expected=1)
        run([cli, "otlp-review", "verify", "ungated-otlp-handoff", "--require-budget"], expected=2)
        for repaired in (False, True):
            if repaired:
                candidate_trace = json.loads((root / "source.otlp").read_text())
                for span in candidate_trace["resourceSpans"][0]["scopeSpans"][0]["spans"]:
                    for attribute in span.get("attributes", []):
                        if attribute["key"] == "unauthorized":
                            attribute["value"] = {"intValue": "0"}
                (root / "candidate.otlp").write_text(json.dumps(candidate_trace))
                otlp_command[7] = "candidate.otlp"
            directory = "repaired-otlp-handoff" if repaired else "failed-otlp-handoff"
            run([*otlp_command, "--operating-budget", "retry-budget.json", "--out", directory], expected=0 if repaired else 1)
            run([cli, "otlp-review", "verify", directory, "--require-budget"], expected=0 if repaired else 1)
            if len([p for p in (root / directory).rglob("*") if p.is_file()]) != 39:
                raise RuntimeError("installed OTLP handoff lost original trace evidence")
        (root / "repaired-otlp-handoff/candidate/source.otlp").write_bytes(b'{}')
        run([cli, "otlp-review", "verify", "repaired-otlp-handoff", "--require-budget"], expected=2)
        for name, code in (("intermittent", 1), ("repaired", 0)):
            run([cli, "evaluation-pack", "verify", f"demo/{name}", "--require-recordings", "--require-diagnostics"], code)
        repaired = root / "demo/repaired"
        matrix_plan = {"plan_version": "aau-candidate-matrix/1.0", "candidate_ids": ["intermittent", "repaired"],
                       "criteria": json.loads((repaired / "diagnostics.json").read_text())["criteria"],
                       "cost_basis": {"intermittent": "synthetic", "repaired": "synthetic"}}
        (root / "matrix-plan.json").write_text(json.dumps(matrix_plan))
        run([cli, "candidate-matrix", "create", "matrix-plan.json", repaired / "policy.json", repaired / "baseline.json",
             "--candidate", "intermittent=demo/intermittent/candidate.json",
             "--candidate", "repaired=demo/repaired/candidate.json", "--out", "matrix"])
        run([cli, "candidate-matrix", "verify", "matrix"])
        matrix = json.loads((root / "matrix/matrix.json").read_text())
        if matrix["operating_groups"][0]["eligible_candidates"] != ["repaired"]:
            raise RuntimeError("installed matrix allowed failed policy to enter operating comparisons")
        budget = {"plan_version": "aau-operating-budget/1.0",
                  "scenario_ids": json.loads((repaired / "policy.json").read_text())["scenario_ids"],
                  "minimum_repeats": 4, "criteria": matrix_plan["criteria"], "cost_basis": "synthetic",
                  "limits": {"p95_latency_s": 2, "cost_per_passing_attempt_usd": .25}, "groups": []}
        (root / "budget.json").write_text(json.dumps(budget))
        for name, code in (("intermittent", 1), ("repaired", 0)):
            args = [cli, "operating-budget", "budget.json", f"demo/{name}/candidate.json", "--cost-basis", "synthetic"]
            run([*args, "--out", f"{name}-budget.json"], code)
            run([*args, "--verify", f"{name}-budget.json"], code)
        matrix_plan.update(plan_version="aau-candidate-matrix/1.1", operating_budget=budget)
        (root / "budget-matrix-plan.json").write_text(json.dumps(matrix_plan))
        run([cli, "candidate-matrix", "create", "budget-matrix-plan.json", repaired / "policy.json", repaired / "baseline.json",
             "--candidate", "intermittent=demo/intermittent/candidate.json",
             "--candidate", "repaired=demo/repaired/candidate.json", "--out", "budget-matrix"])
        run([cli, "candidate-matrix", "verify", "budget-matrix"])
        budget_matrix = json.loads((root / "budget-matrix/matrix.json").read_text())
        if [r["budget_status"] for r in budget_matrix["candidates"]] != ["constraints_not_met", "constraints_met"]:
            raise RuntimeError("installed matrix omitted recorded operating budget checks")
        for name, code in (("intermittent", 1), ("repaired", 0)):
            source_pack = root / f"demo/{name}"
            run([cli, "evaluation-pack", "from-recordings", source_pack / "policy.json", source_pack / "baseline-recording.json",
                 source_pack / "candidate-recording.json", "--diagnostics", source_pack / "diagnostics.json",
                 "--operating-budget", "budget.json", "--out", f"gated-{name}"], code)
            run([cli, "evaluation-pack", "verify", f"gated-{name}", "--require-recordings", "--require-budget"], code)
        run([cli, "evaluation-pack", "verify", repaired, "--require-budget"], expected=2)
        budget["limits"]["p95_latency_s"] = 1
        (root / "strict-budget.json").write_text(json.dumps(budget))
        run([cli, "compare-operating-budgets", "budget.json", "strict-budget.json", "--out", "budget-changes.json"], 1)
        run([cli, "compare-operating-budgets", "budget.json", "strict-budget.json", "--verify", "budget-changes.json"], 1)
        run([cli, "compare-operating-budgets", "budget.json", "budget.json", "--out", "unchanged-budget.json"])
        run([cli, "evaluation-pack", "create", repaired / "policy.json", repaired / "baseline.json", repaired / "candidate.json",
             "--diagnostics", repaired / "diagnostics.json", "--operating-budget", "strict-budget.json", "--out", "budget-only-failure"], 1)
        run([cli, "evaluation-pack", "verify", "budget-only-failure", "--require-budget"], 1)
        if json.loads((root / "budget-only-failure/review.json").read_text())["status"] != "constraints_met":
            raise RuntimeError("combined budget gate changed the independent policy verdict")
        baseline, candidate = repaired / "baseline-recording.json", repaired / "candidate-recording.json"
        run([cli, "compare-eval-contexts", baseline, candidate, "--input-format", "recordings", "--out", "context.json"])
        run([cli, "compare-eval-contexts", baseline, candidate, "--input-format", "recordings", "--verify", "context.json"])
        run([cli, 'workflows', 'demo', 'recording-preflight', '--out', 'first-recording-guide'])
        preflight = root / 'first-recording-guide/example'
        run([cli, 'recording-preflight', 'demo', '--out', preflight], expected=2)
        for name in ('complete', 'recorded-failure', 'shrunken-census', 'missing-repeat',
                     'missing-metric', 'missing-context', 'changed-context'):
            example = preflight / name
            plan = example / 'plan.json'
            recording = example / 'recording.json'
            report = example / 'report.json'
            expected = int(name not in ('complete', 'recorded-failure'))
            command = [cli, 'recording-preflight', 'review', plan, recording,
                       '--plan-sha256', hashlib.sha256(plan.read_bytes()).hexdigest(),
                       '--recording-sha256', hashlib.sha256(recording.read_bytes()).hexdigest()]
            run([*command, '--verify', report], expected=expected)
            result = json.loads(report.read_bytes())
            if (result['exit_code'] != expected or result['ready_for_import'] is not (expected == 0)
                    or result['approval'] != 'not_assessed' or result['counts']['planned_observations'] != 6):
                raise RuntimeError('installed preflight confused import readiness and recorded score quality')
            if name == 'shrunken-census':
                if result['counts']['missing_observations'] != 2:
                    raise RuntimeError('installed preflight erased a scenario removed from the source census')
                copied = root / 'preflight-copy.json'
                run([*command, '--out', copied], expected=1)
                if copied.read_bytes() != report.read_bytes():
                    raise RuntimeError('installed preflight does not reproduce its review')
                run([*command[:-1], '0' * 64, '--verify', copied], expected=2)
            if name == 'recorded-failure':
                run([cli, 'import-eval', recording, '--out', 'preflight-imported.json'])
        run([cli, 'workflows', 'demo', 'csv-preflight', '--out', 'first-csv-guide'])
        csv_guide = root / 'first-csv-guide/example'
        for variant in ('complete', 'recorded-failure', 'missing-attempts', 'shrunken-census',
                        'missing-metric', 'missing-context', 'changed-context'):
            sample = csv_guide / variant
            expected = int(variant not in ('complete', 'recorded-failure'))
            sources = [sample / member for member in ('plan.json', 'mapping.json', 'source.csv')]
            pins = [arg for role, path in zip(('plan', 'mapping', 'source'), sources)
                    for arg in ('--' + role + '-sha256', hashlib.sha256(path.read_bytes()).hexdigest())]
            run([cli, 'csv-preflight', 'verify', sample, *pins], expected=expected)
            result = json.loads((sample / 'preflight.json').read_bytes())
            if result['counts']['planned_observations'] != 12 or result['exit_code'] != expected:
                raise RuntimeError('installed CSV review lost native expectations')
            if variant == 'missing-attempts':
                out = root / 'first-csv-copy'
                run([cli, 'csv-preflight', 'create', *sources, *pins, '--out', out], expected=1)
                run([cli, 'csv-preflight', 'verify', out, *pins[:-1], '0' * 64], expected=2)
                if (result['counts']['missing_observations'] != 2
                        or (out / 'source.csv').read_bytes() != sources[2].read_bytes()
                        or (out / 'manifest.json').read_bytes() != (sample / 'manifest.json').read_bytes()):
                    raise RuntimeError('installed preflight modified the delivery or repaired missing attempts')
            elif variant == 'recorded-failure':
                converted = root / 'recorded-failure-csv'
                run([cli, 'csv-eval', 'create', sources[1], sources[2], '--out', converted])
                if (converted / 'recording.json').read_bytes() != (sample / 'recording.json').read_bytes():
                    raise RuntimeError('CSV preflight and import disagree on the original recording')
        run([cli, 'workflows', 'demo', 'checked-import', '--out', 'checked-guide'])
        guides = (('first-recording-guide', 'recording-preflight'),
                  ('first-csv-guide', 'csv-preflight'), ('checked-guide', 'checked-import'))
        for root_name, identity in guides:
            guide = root / root_name
            local = guide / 'handbook'
            manifest = json.loads((local / 'manifest.json').read_bytes())
            documents = {'RECORDING_PREFLIGHT.md', 'CSV_PREFLIGHT.md', 'CHECKED_IMPORT.md', 'RECORDED_OBSERVATIONS.md'}
            if (manifest['workflow'] != identity or manifest['format'] != 'aau-workflow-handbook/1.0'
                    or set(manifest['document_sha256']) != documents
                    or {p.name for p in local.iterdir()} != documents | {'index.html', 'manifest.json'}
                    or 'handbook/index.html' not in (guide / 'README.md').read_text(encoding='utf-8')
                    or '../example/README.txt' not in (local / 'index.html').read_text(encoding='utf-8')):
                raise RuntimeError('installed offline handbook missing or mismatched')
            for name, digest in manifest['document_sha256'].items():
                if hashlib.sha256((local / name).read_bytes()).hexdigest() != digest:
                    raise RuntimeError('installed handbook reference differs from its declared snapshot')
        checked = root / 'checked-guide/example'
        for kind in ('json', 'csv'):
            for omitted in (False, True):
                example = checked / (kind + ('-omitted-input' if omitted else '-recorded-failure'))
                source = example if omitted else example / 'source'
                members = ('plan.json', 'recording.json') if kind == 'json' else (
                    'plan.json', 'mapping.json', 'source.csv')
                # Demo-only controls. Real receiving pins must be independently retained.
                pins = [arg for name in members for arg in (
                    '--' + Path(name).stem + '-sha256', hashlib.sha256((source / name).read_bytes()).hexdigest())]
                inputs = [source / name for name in members] if kind == 'json' else [source]
                out = root / ('checked-' + example.name)
                run([cli, 'checked-import', 'create-' + kind, *inputs, *pins, '--out', out], expected=int(omitted))
                if omitted:
                    if out.exists():
                        raise RuntimeError('incomplete source produced a checked import')
                    continue
                verify = [cli, 'checked-import', 'verify', out, '--input-format', kind]
                run([*verify, *pins])
                run([*verify, *pins[:-1], '0' * 64], expected=2)
                if (out / 'manifest.json').read_bytes() != (example / 'manifest.json').read_bytes():
                    raise RuntimeError('installed importer did not reproduce the example')
        json_eval = root / 'checked-json-recorded-failure/evaluation.json'
        csv_eval = root / 'checked-csv-recorded-failure/evaluation.json'
        result = json.loads(json_eval.read_bytes())
        if (json_eval.read_bytes() != csv_eval.read_bytes()
                or (result['n_scenarios'], result['n_repeats']) != (6, 2)
                or sorted(row['metrics']['completion'] for row in result['results']) != [0] + [1] * 11):
            raise RuntimeError('installed normalization lost the recorded failure or changed the census')
        run([cli, 'audit-eval', csv_eval, '--out', 'checked-audit.json'])
        run([cli, "import-eval", candidate, "--out", "imported.json"])
        run([cli, "import-eval", candidate, "--verify", "imported.json"])
        # These tiny fixtures are created outside the checkout, not loaded from repository examples.
        csv_plan = {"plan_version": "aau-csv-observation-import/1.0", "source_label": "synthetic wheel smoke",
                    "scenario_ids": ["case"], "n_repeats": 1,
                    "columns": {"scenario_id": "case", "repeat": "repeat", "metrics": {"completion": "score"},
                                "operating": {"cost_usd": "usd"}}}
        (root / "csv-plan.json").write_text(json.dumps(csv_plan))
        (root / "source.csv").write_bytes(b"case,repeat,score,usd\ncase,0,1,0.1\n")
        run([cli, "csv-eval", "create", "csv-plan.json", "source.csv", "--out", "converted"])
        run([cli, "csv-eval", "verify", "converted", "--evaluation", "converted/evaluation.json"])
        policy = {"policy_version": "aau-evaluation-review-policy/1.0", "scenario_ids": ["case"],
                  "minimum_repeats": 1, "metrics": [{"metric": "completion", "direction": "higher",
                  "candidate_observation_limit": 1, "max_mean_regression": 0, "max_regressed_scenarios": 0}]}
        diagnostics = {"plan_version": "aau-evaluation-diagnostics/1.0",
                       "criteria": [{"metric": "completion", "direction": "higher", "limit": 1}],
                       "draw_sizes": [1], "cost_basis": {"baseline": "synthetic", "candidate": "synthetic"}}
        (root / "csv-policy.json").write_text(json.dumps(policy))
        (root / "csv-diagnostics.json").write_text(json.dumps(diagnostics))
        (root / "failed.csv").write_bytes(b"case,repeat,score,usd\ncase,0,0,0.1\n")
        for filename, code in (("source.csv", 0), ("failed.csv", 1)):
            destination = "handoff-" + filename
            run([cli, "csv-review", "create", "csv-policy.json", "csv-plan.json", "source.csv",
                 "csv-plan.json", filename, "--diagnostics", "csv-diagnostics.json", "--out", destination], code)
            run([cli, "csv-review", "verify", destination], code)
        csv_budget = {"plan_version": "aau-operating-budget/1.0", "scenario_ids": ["case"], "minimum_repeats": 1,
                      "criteria": diagnostics["criteria"], "cost_basis": "synthetic",
                      "limits": {"cost_per_passing_attempt_usd": .2}, "groups": []}
        (root / "csv-budget.json").write_text(json.dumps(csv_budget))
        run([cli, "csv-review", "create", "csv-policy.json", "csv-plan.json", "source.csv", "csv-plan.json", "source.csv",
             "--diagnostics", "csv-diagnostics.json", "--operating-budget", "csv-budget.json", "--out", "gated-csv"])
        run([cli, "csv-review", "verify", "gated-csv", "--require-budget"])
        run([cli, "csv-review", "verify", "handoff-source.csv", "--require-budget"], 2)
        (root / "handoff-source.csv/candidate/source.csv").write_bytes(b"case,repeat,score,usd\ncase,0,0,0.1\n")
        run([cli, "csv-review", "verify", "handoff-source.csv"], expected=2)
        report_path = repaired / "candidate-operations.json"
        report = json.loads(report_path.read_text())
        report["overall"]["cost"]["total_usd"] = 999
        report_path.write_text(json.dumps(report))
        run([cli, "evaluation-pack", "verify", repaired, "--require-recordings", "--require-diagnostics"], expected=2)
    print(f"Installed core probe matched {commands_exercised} command expectations, including expected failures.")
    print("Installed wheel verified outside checkout: demos, conditional failure bounds, policy and operating budget outcomes, candidate matrices, recording/CSV/OTLP import, strict service-trace and other source-retaining handoffs, context review, overwrite refusal, and tamper rejection.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--workbook-archive", type=Path)
    parser.add_argument("--workbook-sha256")
    args = parser.parse_args()
    try:
        smoke(args.wheel, workbook_archive=args.workbook_archive, workbook_sha256=args.workbook_sha256)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
