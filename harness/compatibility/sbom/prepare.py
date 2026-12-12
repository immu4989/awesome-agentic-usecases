"""Explicit download of a checksum-pinned Syft release into a new isolated directory."""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import platform
import tarfile
import urllib.request


VERSION = '1.57.2'
COMMIT = '1a72047fd46c72e0a12ee77e24b23d2316753d08'
ARCHIVES = {
    ('Darwin', 'arm64'): ('syft_1.57.2_darwin_arm64.tar.gz', 28_288_967,
                         '38afbcc03a9d9afac2d7572432fd2c435e051e03930582ea90f4710ffb515224'),
    ('Linux', 'x86_64'): ('syft_1.57.2_linux_amd64.tar.gz', 31_486_443,
                        'ad92bd3ec1b94a3df01d4d0aec199afa9c42b72e86da436ff5f837914d32706b'),
}
RELEASE = f'https://github.com/anchore/syft/releases/download/v{VERSION}/'


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def extract(archive, destination):
    """Extract bounded regular files only; reject links, paths, and duplicate members."""
    with tarfile.open(archive, 'r:gz') as stream:
        members = stream.getmembers()
        names = set()
        total = 0
        for member in members:
            parts = PurePosixPath(member.name).parts
            if (len(parts) != 1 or parts[0] in ('.', '..') or '\\' in member.name
                    or not member.isfile() or member.size < 0 or member.name in names):
                raise ValueError('unexpected producer archive member')
            names.add(member.name)
            total += member.size
        if len(members) > 20 or total > 200_000_000 or not {'syft', 'LICENSE'} <= names:
            raise ValueError('producer archive missing required files or exceeds bounds')
        for member in members:
            source = stream.extractfile(member)
            if source is None:
                raise ValueError('producer archive member unreadable')
            target = destination / member.name
            with source, target.open('xb') as output:
                while chunk := source.read(1024 * 1024):
                    output.write(chunk)
            target.chmod(0o755 if member.name == 'syft' else 0o644)


def prepare(output):
    if output.exists() or output.is_symlink():
        raise ValueError('preparation output must be a new directory')
    target = ARCHIVES.get((platform.system(), platform.machine()))
    if target is None:
        raise ValueError('reviewed bootstrap supports Linux x86_64 and macOS arm64 only')
    filename, size, checksum = target
    output.mkdir(parents=True, exist_ok=False)
    archive = output / filename
    digest = hashlib.sha256()
    received = 0
    with urllib.request.urlopen(RELEASE + filename, timeout=60) as source:
        with archive.open('xb') as destination:
            while chunk := source.read(1024 * 1024):
                received += len(chunk)
                if received > size:
                    raise ValueError('producer download larger than reviewed size')
                digest.update(chunk)
                destination.write(chunk)
    if received != size or digest.hexdigest() != checksum:
        raise ValueError('producer download checksum or size mismatch')
    extract(archive, output)
    receipt = {
        'preparation_version': 'aau-syft-preparation/1.0', 'producer': 'Syft',
        'version': VERSION, 'source_commit': COMMIT, 'archive': filename,
        'archive_bytes': size, 'archive_sha256': checksum, 'archive_url': RELEASE + filename,
        'binary_sha256': sha256((output / 'syft').read_bytes()),
        'license_sha256': sha256((output / 'LICENSE').read_bytes()),
        'boundary': ('Official release checksum match, not an independently verified release '
                     'signature, reproducible binary build, security approval, or OS air gap.'),
    }
    with (output / 'preparation.json').open('x', encoding='utf-8') as stream:
        stream.write(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    print(f'Prepared isolated producer: {output.resolve() / "syft"}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        prepare(args.out)
    except (OSError, ValueError, tarfile.TarError) as error:
        parser.exit(2, f'Syft preparation failed: {error}\n')
