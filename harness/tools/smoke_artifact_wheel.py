"""Exercise optional native artifact receiving from a trusted wheel outside its checkout."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import venv


def smoke(wheel, cosign):
    wheel, cosign = wheel.resolve(strict=True), cosign.resolve(strict=True)
    if not wheel.is_file() or wheel.suffix != '.whl' or not wheel.name.startswith('aau_harness-'):
        raise ValueError('provide one trusted locally built AAU wheel')
    cases = ('signed-matched', 'artifact-substitution', 'key-substitution', 'payload-tamper',
             'signature-tamper', 'signed-unexpected-parameters', 'receiver-builder-mismatch')
    commands = 0
    with tempfile.TemporaryDirectory(prefix='aau-artifact-wheel-') as temporary:
        root = Path(temporary)
        venv.EnvBuilder(with_pip=True).create(root / 'venv')
        binary = root / 'venv' / ('Scripts' if os.name == 'nt' else 'bin')
        python = binary / ('python.exe' if os.name == 'nt' else 'python')
        cli = binary / ('aau.exe' if os.name == 'nt' else 'aau')
        env = {key: value for key, value in os.environ.items() if key not in ('PYTHONPATH', 'PYTHONHOME')}
        env['PYTHONNOUSERSITE'] = '1'

        def run(arguments, expected=0):
            nonlocal commands
            result = subprocess.run([str(arg) for arg in arguments], cwd=root, env=env,
                                    capture_output=True, text=True, timeout=240)
            if result.returncode != expected:
                raise RuntimeError(f'installed artifact command returned {result.returncode}, expected {expected}: '
                                   + result.stdout + result.stderr)
            commands += 1
            return result.stdout

        run([python, '-I', '-m', 'pip', '--isolated', 'install', '--no-index', '--no-deps',
             '--disable-pip-version-check', wheel])
        location = Path(run([python, '-I', '-c', 'import aau_harness; print(aau_harness.__file__)']).strip()).resolve()
        if (root / 'venv').resolve() not in location.parents:
            raise RuntimeError('artifact probe imported outside the isolated installation')
        run([cli, 'artifact-review', 'demo', '--cosign', cosign, '--out', 'demo'])
        for name in cases:
            packet = root / 'demo' / name
            pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
            expected = 0 if name == 'signed-matched' else 1
            run([cli, 'artifact-review', 'verify', packet, '--cosign', cosign, '--plan-sha256', pin], expected)
            report = json.loads((packet / 'report.json').read_bytes())
            if (report['exit_code'] != expected or report['security_decision'] != 'not_assessed'
                    or report['approval'] != 'not_assessed'):
                raise RuntimeError('installed review lost its expected diagnostic or approval boundary')
        packet = root / 'demo' / 'signed-matched'
        pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
        run([cli, 'artifact-review', 'verify', packet, '--cosign', cosign, '--plan-sha256', '0' * 64], 2)
        run([cli, 'artifact-review', 'demo', '--cosign', cosign, '--out', 'demo'], 2)
        run([cli, 'artifact-review', 'create', packet / 'plan.json', packet / 'source.bundle.json',
             packet / 'artifact.bin', packet / 'public-key.pem', '--cosign', cosign,
             '--plan-sha256', pin, '--out', 'fresh'])
        run([cli, 'artifact-review', 'verify', 'fresh', '--cosign', cosign, '--plan-sha256', pin])
        report_path = packet / 'report.json'
        report = json.loads(report_path.read_bytes())
        report['approval'] = 'approved'
        changed = (json.dumps(report, indent=2) + '\n').encode()
        report_path.write_bytes(changed)
        manifest_path = packet / 'manifest.json'
        manifest = json.loads(manifest_path.read_bytes())
        manifest['files_sha256']['report.json'] = hashlib.sha256(changed).hexdigest()
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')
        run([cli, 'artifact-review', 'verify', packet, '--cosign', cosign, '--plan-sha256', pin], 2)
    print(f'Installed artifact review matched {commands} command expectations, including native negative controls.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wheel', type=Path)
    parser.add_argument('--cosign', type=Path, required=True)
    args = parser.parse_args()
    smoke(args.wheel, args.cosign)
