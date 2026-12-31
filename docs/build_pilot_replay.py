"""Stage only reviewed source bytes; prove the two independent evidence downloads replay together."""
import argparse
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
sys.path[:0] = [str(ROOT / 'docs'), str(ROOT / 'harness/tools')]
from pilot_replay_inventory import MEMBERS, archive_bytes  # noqa: E402
from pilot_starter_archive import _read as source_bytes  # noqa: E402
from receive_workbook import MAX_TOTAL, _parents, _read  # noqa: E402


TEMPLATE = 'docs/pilot_replay_template.html.in'
BUILDERS = ('docs/build_pilot_replay.py', 'docs/pilot_replay_inventory.py', 'docs/pilot_starter_archive.py', TEMPLATE)
REPO = 'immu4989/awesome-agentic-usecases'
SOURCE = 'pilot-replay.zip'
EVIDENCE = {'guide': 'pilot-guide/pilot-field-guide.zip', 'workbook': 'evaluator-workbook/evaluator-start.zip'}


def require(condition):
    if not condition:
        raise ValueError('pilot_replay_publication_rejected')


def committed(root, revision):
    """Bind all selected files, including publication helpers, to original LF bytes."""
    require(re.fullmatch('[0-9a-f]{40}', revision or '')
            and subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root).decode().strip() == revision)
    expected = set((*MEMBERS, *BUILDERS))
    raw = subprocess.check_output(['git', 'archive', '--format=tar', revision, '--', *sorted(expected)], cwd=root)
    verified = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as source:
        for item in source:
            if item.isdir():
                continue
            require(item.isfile() and item.name in expected)
            content = source.extractfile(item).read()
            require(content == source_bytes(root / item.name))
            verified[item.name] = content
            expected.remove(item.name)
    require(not expected)
    return verified


def _download(path):
    require('..' not in path.parts)
    _parents(path)
    return _read(path, MAX_TOTAL)


def rehearse(sources, evidence, downloads=None):
    """Run only a fresh copy of committed source. Never unpack or execute a downloaded archive."""
    with TemporaryDirectory(prefix='aau-pair-') as temporary:
        work = Path(temporary).resolve()
        source = work / 'pilot-replay'
        for name in MEMBERS:
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as stream:
                stream.write(sources[name])
        raw = archive_bytes(source)
        wanted = {SOURCE: raw, **{Path(EVIDENCE[k]).name: data for k, data in evidence.items()}}
        if downloads is not None:
            require(set(p.name for p in downloads.iterdir()) == set(wanted))
            for name, expected in wanted.items():
                require(_download(downloads / name) == expected)
        for key, data in evidence.items():
            with (work / Path(EVIDENCE[key]).name).open('xb') as stream:
                stream.write(data)
        command = [sys.executable, '-I', '-B', '-S', 'pilot-replay/harness/tools/replay_pilot_pair.py']
        for args in (['receive', '--guide', 'pilot-field-guide.zip', '--workbook', 'evaluator-start.zip',
                      '--out', 'meeting'], ['verify-folder', 'meeting']):
            subprocess.run([*command, *args], cwd=work, check=True, capture_output=True, timeout=120)
        receipt = json.loads(source_bytes(work / 'meeting/receipt.json'))
        for key, data in evidence.items():
            require(receipt[key]['archive_sha256'] == sha256(data).hexdigest()
                    and receipt[key]['archive_bytes'] == len(data))
        require(raw == archive_bytes(source))
        return wanted, receipt


def publication(sources, revision, repository, evidence, downloads=None):
    require(re.fullmatch('[a-zA-Z0-9-]+/[a-zA-Z0-9_][a-zA-Z0-9._-]*', repository)
            and re.fullmatch('[0-9a-f]{40}', revision))
    files, receipt = rehearse(sources, evidence, downloads)
    descriptors = {name: {'sha256': sha256(raw).hexdigest(), 'bytes': len(raw)} for name, raw in files.items()}
    url = f'https://github.com/{repository}/commit/{revision}'
    metadata = {
        'schema': 'aau-pilot-replay-downloads/1.0', 'source_commit': revision, 'source_url': url,
        'downloads': descriptors, 'synthetic': True, 'receipt': receipt,
        'source_members_sha256': {k: sha256(sources[k]).hexdigest() for k in MEMBERS},
        'boundary': 'Replays fixed teaching files. Check publisher identity and approve code separately.',
    }
    values = {'REVISION': revision, 'SOURCE_URL': url}
    for key, name in {'source': SOURCE, **EVIDENCE}.items():
        item = descriptors[Path(name).name]
        values[key.upper() + '_SHA'] = item['sha256']
        values[key.upper() + '_KIB'] = f"{(item['bytes'] + 1023) // 1024:,}"
    html = sources[TEMPLATE].decode()
    for key, value in values.items():
        require('{{' + key + '}}' in html)
        html = html.replace('{{' + key + '}}', value)
    require('{{' not in html)
    return {SOURCE: files[SOURCE], 'index.html': html.encode(),
            'build.json': (json.dumps(metadata, sort_keys=True, indent=2) + '\n').encode(),
            'SHA256SUMS': ''.join(f"{v['sha256']}  {k}\n" for k, v in descriptors.items()).encode()}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--check-downloads', type=Path, help='check all three downloads against a trusted local build')
    modes.add_argument('--source-digest', metavar='COMMIT', help='derive only the expected source ZIP hash at trusted HEAD')
    args = parser.parse_args()
    if args.source_digest is not None:
        sources = committed(ROOT, args.source_digest)
        raw = archive_bytes(ROOT)
        require(committed(ROOT, args.source_digest) == sources)
        print(f'{sha256(raw).hexdigest()}  {SOURCE}')
        return
    revision = os.environ.get('GITHUB_SHA')
    sources = committed(ROOT, revision)
    site = ROOT / 'docs/pilot-replay'
    evidence = {k: _download(ROOT / 'docs' / path) for k, path in EVIDENCE.items()}
    files = publication(sources, revision, os.environ.get('GITHUB_REPOSITORY', REPO), evidence,
                        args.check_downloads.absolute() if args.check_downloads is not None else None)
    require(committed(ROOT, revision) == sources)
    require(all(_download(ROOT / 'docs' / path) == evidence[k] for k, path in EVIDENCE.items()))
    if args.check_downloads is None:
        site.mkdir()
        for name, raw in files.items():
            with (site / name).open('xb') as stream:
                stream.write(raw)
    require({p.name for p in site.iterdir()} == set(files))
    require(all(_download(site / name) == raw for name, raw in files.items()))
    print(f'Replayed both teaching archives outside the checkout with {len(MEMBERS)} listed source files.')
    print(files['SHA256SUMS'].decode(), end='')


if __name__ == '__main__':
    main()
