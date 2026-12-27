"""Offline contrast tests for the optional Cosign download, never a network request."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
import runpy
from unittest.mock import Mock
from urllib.error import HTTPError
import sys

import pytest


@pytest.fixture
def probe(monkeypatch):
    monkeypatch.setattr(sys, 'path', sys.path.copy())
    script = Path(__file__).resolve().parents[1] / 'compatibility/artifact/prepare.py'
    download = runpy.run_path(str(script))['download']
    fetch, sleep = Mock(), Mock()
    monkeypatch.setattr('urllib.request.urlopen', fetch)
    monkeypatch.setattr('time.sleep', sleep)
    return download, fetch, sleep


URL = 'https://example.invalid/release'
PAYLOAD = b'fixture'
PIN = sha256(PAYLOAD).hexdigest()


def response(code, hint=None):
    return HTTPError(URL, code, 'error', {} if hint is None else {'Retry-After': hint}, BytesIO())


def test_temporary_overload_then_original_pinned_bytes(probe, tmp_path):
    download, fetch, sleep = probe
    first, second = response(503, '8'), response(502)
    fetch.side_effect = first, second, BytesIO(PAYLOAD)
    download(URL, tmp_path / 'binary', len(PAYLOAD), PIN)
    assert first.closed and second.closed
    assert (tmp_path / 'binary').read_bytes() == PAYLOAD
    assert [call.args for call in sleep.call_args_list] == [(8,), (5,)]
    assert fetch.call_count == 3
    assert all(call.args == (URL,) and call.kwargs == {'timeout': 60} for call in fetch.call_args_list)


@pytest.mark.parametrize('code,hint,attempts', [
    (504, None, 3), (503, '1', 3), (403, None, 1), (404, None, 1),
    (503, '31', 1), (503, 'Wed, 21 Oct 2015 07:28:00 GMT', 1), (503, '-1', 1),
])
def test_no_unbounded_or_early_retry(probe, tmp_path, code, hint, attempts):
    download, fetch, sleep = probe
    fetch.side_effect = [response(code, hint) for _ in range(3)]
    with pytest.raises(HTTPError):
        download(URL, tmp_path / 'binary', len(PAYLOAD), PIN)
    assert fetch.call_count == attempts and sleep.call_count == attempts - 1
    assert not (tmp_path / 'binary').exists()


@pytest.mark.parametrize('bad', [b'changed', PAYLOAD + b'x', PAYLOAD[:-1]])
def test_wrong_bytes_never_trigger_another_attempt(probe, tmp_path, bad):
    download, fetch, sleep = probe
    fetch.side_effect = BytesIO(bad), BytesIO(PAYLOAD)
    with pytest.raises(ValueError, match='size'):
        download(URL, tmp_path / 'binary', len(PAYLOAD), PIN)
    assert fetch.call_count == 1
    sleep.assert_not_called()
