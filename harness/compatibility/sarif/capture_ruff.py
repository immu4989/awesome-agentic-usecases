"""Capture pinned Ruff's native SARIF for two fixed synthetic inputs, not received source code."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


def capture(executable, license_path, output):
    if output.exists() or output.is_symlink():
        raise ValueError('capture output must be new')
    executable = executable.resolve(strict=True)
    license_bytes = license_path.read_bytes()
    if not license_bytes.startswith(b'MIT License\n') or len(license_bytes) > 100_000:
        raise ValueError('expected bounded installed Ruff license')
    environment = {'PATH': os.defpath, 'LANG': 'C.UTF-8'}
    with tempfile.TemporaryDirectory(prefix='aau-sarif-producer-') as temporary:
        def run(args, source=None):
            return subprocess.run([str(executable), *args], input=source, capture_output=True,
                                  cwd=temporary, env=environment, timeout=30)
        version = run(['--version'])
        if version.returncode or version.stdout.strip() != b'ruff 0.16.0':
            raise ValueError('capture requires reviewed Ruff 0.16.0')
        results, entries = {}, []
        for name, source, expected in (('finding', b'print(missing_name)\n', 1), ('empty', b'print(1)\n', 0)):
            args = ['check', '--isolated', '--no-cache', '--select', 'F821', '--output-format', 'sarif',
                    '--stdin-filename', '/synthetic/aau-sarif/example.py', '-']
            result = run(args, source)
            parsed = json.loads(result.stdout)
            if (result.returncode != expected or parsed['version'] != '2.1.0'
                    or len(parsed['runs'][0]['results']) != expected):
                raise ValueError('native producer expectation failed')
            results[name + '.sarif'] = result.stdout
            entries.append({'name': name, 'producer_exit_code': result.returncode,
                            'source_utf8': source.decode(), 'arguments': args,
                            'sarif_sha256': hashlib.sha256(result.stdout).hexdigest()})
    results['LICENSE.ruff'] = license_bytes
    results['capture.json'] = (json.dumps({'producer': 'ruff 0.16.0', 'captures': entries,
        'boundary': 'Maintainer-run fixed synthetic formatter probe, not security scanning, independent reproduction or authentic supplier evidence.'},
        indent=2, sort_keys=True) + '\n').encode()
    output.mkdir(parents=True, exist_ok=False)
    for name, raw in results.items():
        with (output / name).open('xb') as stream:
            stream.write(raw)
    print('Captured two unmodified native SARIF exports and the installed producer license.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ruff', type=Path, required=True)
    parser.add_argument('--license', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    capture(args.ruff, args.license, args.out)
