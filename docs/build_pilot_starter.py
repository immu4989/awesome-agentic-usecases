"""Build the AAU practice site from fixed, trusted sources only; no external submissions."""
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'docs'))
try:
    from pilot_starter_archive import MEMBERS, _read, archive_bytes
    from pilot_self_check import feedback_pages, SELF_INPUTS
finally:
    sys.path.pop(0)


BUILDERS = ('docs/build_pilot_starter.py', 'docs/pilot_starter_archive.py', 'docs/pilot_starter_template.html.in',
            *SELF_INPUTS)
DEFAULT_REPO = 'immu4989/awesome-agentic-usecases'
PUBLIC = ('cases.json', 'worksheet.json', 'index.html')


def require(value):
    if not value:
        raise ValueError('pilot_starter_source_or_preview_mismatch')


def committed(root, requested):
    """Match every raw source to HEAD, not just tracked paths or working-tree status."""
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root).decode().strip()
    require(requested == revision and re.fullmatch('[a-f0-9]{40}', revision))
    expected = set((*MEMBERS, *BUILDERS))
    raw = subprocess.check_output(['git', 'archive', '--format=tar', revision, '--', *sorted(expected)], cwd=root)
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as archive:
        for member in archive:
            if member.isdir():
                continue
            require(member.isfile() and member.name in expected)
            require(archive.extractfile(member).read() == _read(root / member.name))
            expected.remove(member.name)
    require(not expected)
    return revision


def practice(source, work):
    """Run only the trusted source copy in isolation, never an unpacked or received ZIP."""
    kit = work / 'exercise'
    cmd = [sys.executable, '-I', '-B', '-S', source / 'harness/tools/pilot_exercise.py']
    prepared = subprocess.check_output([*cmd, 'prepare', '--public-practice', '--out', kit],
                                       cwd=work, text=True, timeout=60)
    pins = dict(line.split('=', 1) for line in prepared.splitlines() if '=' in line)
    subprocess.run([*cmd, 'verify', kit, '--control-sha256', pins['control_sha256']],
                   cwd=work, check=True, capture_output=True, timeout=60)
    subprocess.run([*cmd, 'verify-sheet', kit / 'participant', '--sheet-sha256', pins['sheet_sha256']],
                   cwd=work, check=True, capture_output=True, timeout=60)
    files = {f'practice/{name}': _read(kit / 'participant' / name) for name in PUBLIC}
    # The optional public teaching key is never part of the participant directory.
    feedback = feedback_pages(files['practice/cases.json'], _read(kit / 'evaluator/control.json'), ROOT, _read)
    paired = work / 'paired'
    subprocess.run([*cmd, 'agreement-demo', '--out', paired], cwd=work,
                   check=True, capture_output=True, timeout=60)
    report = json.loads(_read(paired / 'comparison/report.json'))
    require(report['control_sha256'] == pins['control_sha256']
            and report['initial_round']['agree_wrong'] == 10
            and report['latest']['agree_correct'] == 20)
    return files, pins['sheet_sha256'], feedback, _read(paired / 'comparison/review.html')


def build(destination, revision, repository=DEFAULT_REPO):
    """Build in a new directory. For production, main() checks all inputs before and after."""
    require(re.fullmatch('[a-f0-9]{40}', revision) and
            re.fullmatch('[A-Za-z0-9-]+/[A-Za-z0-9_][A-Za-z0-9_.-]*', repository))
    require(not destination.exists() and not destination.is_symlink())
    with TemporaryDirectory(prefix='aau-starter-') as temporary:
        work = Path(temporary).resolve()
        source = work / 'source'
        for name in MEMBERS:
            target = source / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('xb') as stream:
                stream.write(_read(ROOT / name))
        raw = archive_bytes(source)
        files, sheet_hash, feedback, agreement = practice(source, work)
        require(raw == archive_bytes(ROOT))
    checksum = sha256(raw).hexdigest()
    url = f'https://github.com/{repository}'
    metadata = {'schema': 'aau-pilot-starter/1.0', 'source_commit': revision,
                'source_url': f'{url}/commit/{revision}', 'source_files': len(MEMBERS),
                'zip_file': 'pilot-starter.zip', 'zip_sha256': checksum, 'zip_bytes': len(raw),
                'sheet_sha256': sheet_hash,
                'self_check_sha256': sha256(feedback['self-check.html']).hexdigest(),
                'compare_sha256': sha256(feedback['compare.html']).hexdigest(),
                'agreement_sha256': sha256(agreement).hexdigest(),
                'practice_files': {path: sha256(content).hexdigest() for path, content in files.items()},
                'synthetic': True, 'boundary': 'Public teaching form, not a secret assessment or source authentication.'}
    index = _read(ROOT / 'docs/pilot_starter_template.html.in').decode()
    values = {'SIZE': f'{(len(raw) + 1023) // 1024:,}', 'DIGEST': checksum, 'SHORT': revision[:12],
              'SOURCE': metadata['source_url'], 'GUIDE': f'{url}/blob/{revision}/docs/PILOT_EXERCISE.md'}
    for key, text in values.items():
        require(index.count('{{' + key + '}}') == 1)
        index = index.replace('{{' + key + '}}', text)
    require('{{' not in index)
    files.update({**feedback, 'agreement.html': agreement,
                  'pilot-starter.zip': raw, 'SHA256SUMS': f'{checksum}  pilot-starter.zip\n'.encode(),
                  'build.json': (json.dumps(metadata, indent=2, sort_keys=True) + '\n').encode(),
                  'index.html': index.encode()})
    destination.mkdir()
    (destination / 'practice').mkdir()
    for name, data in files.items():
        with (destination / name).open('xb') as stream:
            stream.write(data)
    return metadata


def main():
    require(len(sys.argv) == 1)
    revision = committed(ROOT, os.environ.get('GITHUB_SHA'))
    result = build(ROOT / 'docs/pilot-starter', revision, os.environ.get('GITHUB_REPOSITORY', DEFAULT_REPO))
    committed(ROOT, revision)
    print(f"Pilot starter from {revision}: {result['zip_bytes']} bytes, SHA-256 {result['zip_sha256']}")


if __name__ == '__main__':
    main()
