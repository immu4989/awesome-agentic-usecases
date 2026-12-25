"""Exercise the public journey-review workflow and independently challenge packet replay."""

import hashlib
import json
import socket
import subprocess

import pytest

from aau_harness import burden_pack
from aau_harness.burden_demo import create_demo
from aau_harness.catalog_cli import main


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False) + '\n').encode()


def verify(path, pin):
    return main(['burden-review', 'verify', str(path), '--plan-sha256', pin])


@pytest.fixture
def packet(tmp_path):
    create_demo(tmp_path / 'demo')
    path = tmp_path / 'demo' / 'survivor-bias'
    return path, sha((path / 'plan.json').read_bytes())


def test_demo_routes_work_offline_with_explicit_denominators(tmp_path, monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail('unexpected network or process execution')

    monkeypatch.setattr(socket, 'create_connection', blocked)
    monkeypatch.setattr(socket, 'socket', blocked)
    monkeypatch.setattr(subprocess, 'Popen', blocked)
    root = tmp_path / 'examples'
    assert main(['burden-review', 'demo', '--out', str(root)]) == 0
    assert main(['burden-review', 'demo', '--out', str(root)]) == 2
    guide = (root / 'README.md').read_text(encoding='utf-8')
    for variant, expected, text in (
        ('complete', 0, 'No diagnostic tripwires'),
        ('faster-more-work', 1, '30 more seconds of recorded applicant effort'),
        ('survivor-bias', 1, '2 of 4 completed'),
        ('channel-handoff', 1, 'observed channel switches increase'),
        ('unknown-effort', 1, 'Effort is uncertain'),
    ):
        path = root / variant
        pin = sha((path / 'plan.json').read_bytes())
        assert pin in guide
        assert verify(path, pin) == expected
        assert {p.name for p in path.iterdir()} == {
            'plan.json', 'baseline.json', 'candidate.json', 'report.json', 'review.html', 'manifest.json'}
        page = (path / 'review.html').read_text(encoding='utf-8')
        assert text in page and pin in page
        assert "default-src 'none'" in page and '<script' not in page and ' src=' not in page
        assert 'No overall winner' in page or 'no overall winner' in page
        if variant == 'survivor-bias':
            assert '-230 to +370 seconds' in page and 'No pairs' in page and '2 of 4' in page
        if variant == 'unknown-effort':
            assert '3 of 4' in page and '2 of 4' in page and '-20 to 0 seconds' in page
        data = json.loads((path / 'report.json').read_bytes())
        assert data['approval'] == 'not_assessed' and data['exit_code'] == expected


@pytest.mark.parametrize('member', ['plan.json', 'candidate.json', 'baseline.json', 'report.json', 'review.html'])
def test_repaired_manifest_does_not_promote_substituted_or_rewritten_members(packet, member):
    path, pin = packet
    original = (path / member).read_bytes()
    forged = (path.parent / 'complete' / member).read_bytes()
    if original == forged:  # Even harmless whitespace changes alter an independently fixed input.
        forged += b' '
    (path / member).write_bytes(forged)
    manifest = json.loads((path / 'manifest.json').read_bytes())
    assert encode(manifest) == (path / 'manifest.json').read_bytes()
    manifest['files_sha256'][member] = sha(forged)
    (path / 'manifest.json').write_bytes(encode(manifest))
    assert verify(path, pin) == 2


def test_retain_exact_nonnormalized_sources_and_refuse_overwrite(packet, tmp_path):
    original, _ = packet
    plan = json.loads((original / 'plan.json').read_bytes())
    candidate = (original / 'candidate.json').read_bytes() + b'\r\n'
    plan['candidate_sha256'] = sha(candidate)
    raw = json.dumps(plan, separators=(',', ':')).encode()
    (tmp_path / 'scope').write_bytes(raw)
    (tmp_path / 'new-candidate').write_bytes(candidate)
    out = tmp_path / 'new'
    args = ['burden-review', 'create', str(tmp_path / 'scope'), str(original / 'baseline.json'),
            str(tmp_path / 'new-candidate'), '--out', str(out), '--plan-sha256']
    assert main(args + ['0' * 64]) == 2 and not out.exists()
    assert main(args + [sha(raw)]) == 1
    assert (out / 'plan.json').read_bytes() == raw
    assert (out / 'candidate.json').read_bytes() == candidate
    assert main(args + [sha(raw)]) == 2
    assert verify(out, sha(raw)) == 1


@pytest.mark.parametrize('change', ['extra', 'missing', 'directory', 'link', 'forged-manifest', 'wrong-pin'])
def test_bad_inventory_and_wrong_pin_do_not_replay(packet, change, tmp_path, capsys):
    path, pin = packet
    if change == 'extra':
        (path / 'private-source').write_bytes(b'not for output')
    elif change == 'missing':
        (path / 'candidate.json').unlink()
    elif change == 'directory':
        (path / 'extra').mkdir()
    elif change == 'link':
        source = (path / 'review.html').rename(tmp_path / 'outside')
        try:
            (path / 'review.html').symlink_to(source)
        except OSError:
            pytest.skip('symbolic links unavailable')
    elif change == 'forged-manifest':
        (path / 'manifest.json').write_bytes(b'{}')
    else:
        pin = '0' * 64
    assert verify(path, pin) == 2
    result = capsys.readouterr()
    assert not result.out and 'No verified result' in result.err
    assert str(tmp_path) not in result.err and 'private-source' not in result.err


def test_change_between_capture_and_replay_is_not_verified(packet, monkeypatch):
    path, pin = packet
    capture = burden_pack._capture
    calls = []

    def changing(directory):
        files, dirs = capture(directory)
        if calls:
            files['review.html'] += b' '
        calls.append(directory)
        return files, dirs

    monkeypatch.setattr(burden_pack, '_capture', changing)
    assert verify(path, pin) == 2
    assert len(calls) == 2
