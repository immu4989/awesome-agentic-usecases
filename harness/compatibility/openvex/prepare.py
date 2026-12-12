"""Explicit network preparation of the optional, isolated OpenVEX validation helper."""

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import subprocess
import tarfile
import urllib.request


TOOLCHAINS = {
    ('Darwin', 'arm64'): ('go1.25.9.darwin-arm64.tar.gz', 58_059_278,
                         '9528be7329b9770631a6bd09ca2f3a73ed7332bec01d87435e75e92d8f130363'),
    ('Linux', 'x86_64'): ('go1.25.9.linux-amd64.tar.gz', 59_795_542,
                        '00859d7bd6defe8bf84d9db9e57b9a4467b2887c18cd93ae7460e713db774bc1'),
}
SOURCE = Path(__file__).resolve().parent


def extract(archive, destination):
    """Only regular files/directories under go/ from the checksum-verified archive."""
    with tarfile.open(archive, 'r:gz') as stream:
        members = stream.getmembers()
        total = 0
        for member in members:
            parts = PurePosixPath(member.name).parts
            if (not parts or parts[0] != 'go' or '..' in parts or '\\' in member.name
                    or not (member.isfile() or member.isdir()) or member.size < 0):
                raise ValueError('unexpected toolchain archive member')
            total += member.size
        if len(members) > 30_000 or total > 600_000_000:
            raise ValueError('toolchain archive exceeds extraction bounds')
        for member in members:
            target = destination.joinpath(*PurePosixPath(member.name).parts)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                source = stream.extractfile(member)
                if source is None:
                    raise ValueError('toolchain member unreadable')
                with source, target.open('xb') as output:
                    while chunk := source.read(1024 * 1024):
                        output.write(chunk)
                target.chmod(0o755 if member.mode & 0o111 else 0o644)


def prepare(output):
    if output.exists() or output.is_symlink():
        raise ValueError('preparation output must be a new directory')
    target = TOOLCHAINS.get((platform.system(), platform.machine()))
    if target is None:
        raise ValueError('reviewed bootstrap supports Linux x86_64 and macOS arm64 only')
    filename, size, checksum = target
    output.mkdir(parents=True, exist_ok=False)
    output = output.resolve(strict=True)
    archive = output / filename
    digest = hashlib.sha256()
    received = 0
    with urllib.request.urlopen('https://go.dev/dl/' + filename, timeout=120) as source:
        with archive.open('xb') as destination:
            while chunk := source.read(1024 * 1024):
                received += len(chunk)
                if received > size:
                    raise ValueError('toolchain download larger than reviewed size')
                digest.update(chunk)
                destination.write(chunk)
    if received != size or digest.hexdigest() != checksum:
        raise ValueError('toolchain download checksum or size mismatch')
    extract(archive, output)
    go = output / 'go' / 'bin' / 'go'
    build = output / 'build'
    build.mkdir()
    sources = {}
    for name in ('main.go', 'go.mod', 'go.sum'):
        path = SOURCE / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 100_000:
            raise ValueError('invalid or oversized helper source/lock file')
        sources[name] = path.read_bytes()
        with (build / name).open('xb') as destination:
            destination.write(sources[name])
    environment = {
        'PATH': str(go.parent) + os.pathsep + os.defpath,
        'LANG': 'C.UTF-8', 'GOTOOLCHAIN': 'local', 'GOENV': 'off',
        'GOMODCACHE': str(output / 'module-cache'), 'GOCACHE': str(output / 'build-cache'),
        'GOPATH': str(output / 'go-path'), 'GOVCS': '*:off',
        'GOPROXY': 'https://proxy.golang.org', 'GOSUMDB': 'sum.golang.org',
        'CGO_ENABLED': '0',
    }
    # Only this explicit preparation stage fetches reviewed module versions.
    subprocess.run([str(go), 'mod', 'download'], cwd=build, env=environment,
                   check=True, timeout=300)
    if any((build / name).read_bytes() != raw for name, raw in sources.items()):
        raise ValueError('dependency preparation changed a reviewed source or lock file')
    offline = {**environment, 'GOPROXY': 'off', 'GOSUMDB': 'off'}
    subprocess.run([str(go), 'mod', 'verify'], cwd=build, env=offline,
                   check=True, timeout=60)
    binary = output / 'openvex-check'
    subprocess.run([str(go), 'build', '-mod=readonly', '-trimpath', '-buildvcs=false',
                    '-o', str(binary), '.'], cwd=build, env=offline, check=True, timeout=300)
    identity = subprocess.run([str(binary), '--version'], env=offline,
                              capture_output=True, check=True, timeout=15)
    receipt = {
        'toolchain_archive': filename, 'toolchain_sha256': checksum,
        'library_source_commit': '844ce1b6a6a69b6d75faa2aa567d52ab400dd3b9',
        'helper_identity': json.loads(identity.stdout),
        'helper_sha256': hashlib.sha256(binary.read_bytes()).hexdigest(),
        'source_sha256': {name: hashlib.sha256(raw).hexdigest() for name, raw in sources.items()},
        'boundary': 'Network preparation followed by proxy-disabled build; not an OS-enforced air gap or trust attestation.',
    }
    with (output / 'preparation.json').open('x', encoding='utf-8') as destination:
        destination.write(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    print(f'Prepared isolated helper: {binary}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        prepare(args.out)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(2, f'OpenVEX preparation failed: {error}\n')
