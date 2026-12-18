"""Download one checksum-pinned Cosign release and its complete upstream license."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from aau_harness.artifact_verifier import COMMIT, VERSION, platform_pin, prepared_cosign

LICENSE_BYTES = 11_357
LICENSE_SHA256 = 'c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4'
LICENSE_URL = f'https://raw.githubusercontent.com/sigstore/cosign/{COMMIT}/LICENSE'
RELEASE_URL = f'https://github.com/sigstore/cosign/releases/download/v{VERSION}/'


def download(url, target, size, checksum):
    received, calculated = 0, hashlib.sha256()
    with urllib.request.urlopen(url, timeout=60) as source, target.open('xb') as destination:
        while chunk := source.read(1024 * 1024):
            received += len(chunk)
            if received > size:
                raise ValueError('download exceeds reviewed size')
            calculated.update(chunk)
            destination.write(chunk)
    if received != size or calculated.hexdigest() != checksum:
        raise ValueError('download size or checksum mismatch')


def prepare(output):
    if output.exists() or output.is_symlink():
        raise ValueError('preparation output must be new')
    filename, size, checksum, _ = platform_pin()
    output.mkdir(parents=True, exist_ok=False)
    binary = output / filename
    download(RELEASE_URL + filename, binary, size, checksum)
    download(LICENSE_URL, output / 'LICENSE.cosign', LICENSE_BYTES, LICENSE_SHA256)
    binary.chmod(0o500)
    with prepared_cosign(binary) as (_, _, identity):
        receipt = {**identity, 'binary': filename, 'binary_bytes': size,
                   'binary_url': RELEASE_URL + filename, 'license_url': LICENSE_URL,
                   'license_bytes': LICENSE_BYTES, 'license_sha256': LICENSE_SHA256,
                   'upstream_release_signature': 'not_assessed',
                   'boundary': 'Pinned release bytes, not an independently verified upstream release signature or reproducible build.'}
    (output / 'preparation.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(binary.resolve())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    arguments = parser.parse_args()
    try:
        prepare(arguments.out)
    except (OSError, ValueError) as error:
        parser.exit(2, f'Cosign preparation failed: {error}\n')
