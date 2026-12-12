"""Explicit no-index optional-parser installation probe using approved local wheels only."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import venv


def smoke(wheel, parser_wheel, lock):
    if sys.version_info < (3, 11):
        raise ValueError('no-index installation probe requires Python 3.11+; Python 3.10 compatibility dependencies are not bundled')
    for path in (wheel, parser_wheel, lock):
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 20_000_000:
            raise ValueError('bounded regular local artifacts required')
    expected_parser = hashlib.sha256(parser_wheel.read_bytes()).hexdigest()
    # The separately reviewed lock comes from the trusted checkout, never from received evidence.
    if '--hash=sha256:' + expected_parser not in lock.read_text():
        raise ValueError('parser wheel is not in the approved lock')
    with tempfile.TemporaryDirectory(prefix='aau-openacr-install-') as temporary:
        root = Path(temporary)
        venv.EnvBuilder(with_pip=True).create(root / 'venv')
        python = root / 'venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        env = {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'PYTHONHOME')}
        env['PYTHONNOUSERSITE'] = '1'
        def run(args, expected=0):
            result = subprocess.run([str(python), '-I', *map(str, args)], cwd=root, env=env,
                                    capture_output=True, text=True, timeout=60)
            if result.returncode != expected:
                raise RuntimeError(f'optional install smoke expected {expected}: ' + result.stdout + result.stderr)
            return result.stdout
        # AAU must have been independently audited by the caller. This probe is not a source audit.
        run(['-m', 'pip', '--isolated', 'install', '--no-index', '--no-deps', '--disable-pip-version-check', wheel.resolve()])
        cli = ['-m', 'aau_harness.catalog_cli']
        run([*cli, 'openacr-review', 'demo', '--out', 'absent-parser'], 2)
        if (root / 'absent-parser').exists():
            raise RuntimeError('missing dependency created an apparent review')
        run([*cli, 'openacr-review', 'reconciliation-demo', '--out', 'absent-comparison'], 2)
        if (root / 'absent-comparison').exists():
            raise RuntimeError('missing dependency created an apparent comparison')
        run(['-m', 'pip', '--isolated', 'install', '--no-index', '--no-deps', '--only-binary=:all:',
             '--require-hashes', '--disable-pip-version-check', '--find-links', parser_wheel.parent.resolve(), '-r', lock.resolve()])
        run(['-m', 'pip', '--isolated', 'check', '--disable-pip-version-check'])
        location = Path(run(['-c', 'import yaml; print(yaml.__file__)']).strip()).resolve()
        if (root / 'venv').resolve() not in location.parents:
            raise RuntimeError('optional parser resolved outside fresh environment')
        run([*cli, 'openacr-review', 'demo', '--out', 'examples'])
        for variant in ('declared-support', 'missing-component', 'disabled-chapter', 'partial-support',
                        'not-evaluated', 'duplicate-claim', 'unknown-level', 'missing-remarks'):
            packet = root / 'examples' / variant
            pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
            run([*cli, 'openacr-review', 'verify', packet, '--plan-sha256', pin], int(variant != 'declared-support'))
            inspected = json.loads(run([*cli, 'inspect-pack', packet, '--expect', 'openacr-review',
                                       '--plan-sha256', pin], int(variant != 'declared-support')))
            if inspected['assessment']['conformance_decision'] != 'not_assessed':
                raise RuntimeError('generic optional intake invented conformance')
            if json.loads((packet / 'report.json').read_bytes())['conformance_decision'] != 'not_assessed':
                raise RuntimeError('optional reviewer invented conformance')
        run([*cli, 'openacr-review', 'verify', packet, '--plan-sha256', '0' * 64], 2)
        run([*cli, 'inspect-pack', packet], 2)
        run([*cli, 'inspect-pack', packet, '--plan-sha256', '0' * 64], 2)
        (packet / 'review.html').write_bytes((packet / 'review.html').read_bytes() + b' ')
        run([*cli, 'openacr-review', 'verify', packet, '--plan-sha256', pin], 2)
        run([*cli, 'openacr-review', 'reconciliation-demo', '--out', 'associations'])
        for variant in ('supports-and-pass', 'supports-and-failure', 'mixed-issues', 'missing-test',
                        'unmapped-slot', 'applicability-only', 'changed-product', 'unmapped-failure'):
            packet = root / 'associations' / variant
            pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
            run([*cli, 'openacr-review', 'verify-reconciliation', packet, '--plan-sha256', pin],
                int(variant != 'supports-and-pass'))
            run([*cli, 'inspect-pack', packet, '--expect', 'accessibility-claims', '--plan-sha256', pin],
                int(variant != 'supports-and-pass'))
            if json.loads((packet / 'report.json').read_bytes())['conformance_decision'] != 'not_assessed':
                raise RuntimeError('crosswalk invented conformance')
        run([*cli, 'openacr-review', 'verify-reconciliation', packet, '--plan-sha256', '0' * 64], 2)
        (packet / 'tests/source.json').write_bytes((packet / 'tests/source.json').read_bytes() + b' ')
        run([*cli, 'openacr-review', 'verify-reconciliation', packet, '--plan-sha256', pin], 2)
        run([*cli, 'inspect-pack', packet, '--plan-sha256', pin], 2)
        # Existing packets must also fail closed if the optional parser becomes unavailable.
        run(['-m', 'pip', '--isolated', 'uninstall', '-y', 'PyYAML', '--disable-pip-version-check'])
        valid = root / 'examples' / 'declared-support'
        valid_pin = hashlib.sha256((valid / 'plan.json').read_bytes()).hexdigest()
        run([*cli, 'inspect-pack', valid, '--plan-sha256', valid_pin], 2)
        valid = root / 'associations' / 'supports-and-pass'
        valid_pin = hashlib.sha256((valid / 'plan.json').read_bytes()).hexdigest()
        run([*cli, 'inspect-pack', valid, '--plan-sha256', valid_pin], 2)
        print('Optional OpenACR install smoke passed: absent-parser refusal, no-index hash-locked parser install, '
              'eight native-YAML and eight association demos through native and generic verifiers, '
              'tamper rejection, and generic refusal after parser removal. Not an air-gap or source-authenticity attestation.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wheel', type=Path)
    parser.add_argument('parser_wheel', type=Path)
    parser.add_argument('--lock', type=Path, default=Path(__file__).resolve().parents[1] / 'compatibility/openacr/requirements.txt')
    args = parser.parse_args()
    smoke(args.wheel, args.parser_wheel, args.lock)
