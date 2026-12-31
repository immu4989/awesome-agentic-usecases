"""Check the separate reviewer pin and the three-file publication from a fixed local revision."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

import pytest


ROOT = Path(__file__).resolve().parents[2]
TOOL = 'docs/build_pilot_replay.py'
if sys.version_info < (3, 11) or not (ROOT / TOOL).is_file() or not shutil.which('git'):
    pytest.skip('replay publication needs a checkout, Git and Python 3.11+', allow_module_level=True)


def git_env():
    # A parent hook's GIT_DIR, work tree or index must never redirect this test's local Git.
    return {**{k: v for k, v in os.environ.items() if not k.startswith('GIT_')},
            'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull}


def run(root, *args, code=0, revision=''):
    result = subprocess.run([sys.executable, '-I', '-B', '-S', TOOL, *args], cwd=root, capture_output=True,
                            env={**git_env(), 'GITHUB_SHA': revision, 'GITHUB_REPOSITORY': 'test/review'},
                            timeout=120)
    assert result.returncode == code, result.stderr
    return result.stdout


@pytest.fixture(scope='module')
def build(tmp_path_factory):
    root = tmp_path_factory.mktemp('pair-source').resolve()
    with patch.object(sys, 'path', [str(ROOT / 'docs'), *sys.path]), patch.dict(sys.modules):
        import build_pilot_replay as builder
        for name in (*builder.MEMBERS, *builder.BUILDERS):
            target = root / name
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(ROOT / name, target)
    # Only fixture paths are committed, in a brand new temporary repository.
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.autocrlf=false', '-c', 'commit.gpgSign=false',
                                        '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                                        '-c', 'core.hooksPath=' + str(root / 'no-hooks'), *args], cwd=root,
                                       env=git_env())
    git('init', '-q')
    git('add', '--', *builder.MEMBERS, *builder.BUILDERS)
    git('commit', '-qm', 'local fixture')
    revision = git('rev-parse', 'HEAD').decode().strip()
    # No evidence artifacts or release-site directory yet. Neither should be needed for this check.
    pin = run(root, '--source-digest', revision)
    assert not (root / 'docs/pilot-replay').exists()
    return root, revision, pin, builder


def test_approver_rejects_wrong_revision_and_changed_source_or_template(build):
    root, revision, _, builder = build
    assert not run(root, '--source-digest', '0' * 40, code=1)
    for name in ('harness/tools/replay_pilot_pair.py', builder.TEMPLATE):
        path = root / name
        previous = path.read_bytes()
        try:
            path.write_bytes(previous + b'\n')
            assert not run(root, '--source-digest', revision, code=1)
        finally:
            path.write_bytes(previous)


def test_transfer_matches_independent_pin_and_rejects_swapped_or_missing_bytes(build):
    root, revision, pin, builder = build
    with patch.object(sys, 'path', [str(root / 'harness/tools'), str(root / 'harness/src'), *sys.path]), patch.dict(sys.modules):
        import replay_pilot_pair
        _, _, receipt, archives = replay_pilot_pair._expected()
    downloads = root / 'transferred'
    downloads.mkdir()
    for key, raw in archives.items():
        path = root / 'docs' / builder.EVIDENCE[key]
        path.parent.mkdir()
        path.write_bytes(raw)
        (downloads / path.name).write_bytes(raw)
    site = root / 'docs/pilot-replay'
    run(root, revision=revision)
    source = (site / builder.SOURCE).read_bytes()
    assert pin == f'{sha256(source).hexdigest()}  pilot-replay.zip\n'.encode()
    assert sorted(p.name for p in site.iterdir()) == ['SHA256SUMS', 'build.json', 'index.html', 'pilot-replay.zip']
    meta = json.loads((site / 'build.json').read_bytes())
    assert meta['source_commit'] == revision and meta['receipt'] == receipt
    assert meta['source_members_sha256'] == {k: sha256((root / k).read_bytes()).hexdigest() for k in builder.MEMBERS}
    target = downloads / builder.SOURCE
    target.write_bytes(source)
    run(root, '--check-downloads', str(downloads), revision=revision)
    for member in tuple(downloads.iterdir()):
        original = member.read_bytes()
        member.write_bytes(original[:-1])
        assert not run(root, '--check-downloads', str(downloads), revision=revision, code=1)
        member.write_bytes(original)
    (downloads / 'extra').write_bytes(b'unexpected')
    assert not run(root, '--check-downloads', str(downloads), revision=revision, code=1)
    assert (site / builder.SOURCE).read_bytes() == source
