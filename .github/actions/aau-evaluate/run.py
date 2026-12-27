"""Trusted caller-owned adapter execution with an optional approved-suite result gate."""

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import stat
import sys


LIMIT = 2_000_000
DEFAULT_REVIEW = 'aau-evaluation-review'


def require(condition):
    if not condition:
        raise ValueError('evaluation_action_rejected')


def checked(path, *, missing=False):
    require(path.is_absolute() and '..' not in path.parts)
    for member in reversed(path.parents):
        require(not member.is_symlink() and (member.is_dir() or (missing and not member.exists())))
    require(not path.is_symlink() and (missing or path.exists()))
    return path


def local(workspace, value):
    require(isinstance(value, str) and 0 < len(value) <= 500)
    # Existing callers commonly use ./evals/...; do not accept traversal or
    # allow a leading slash after removing the explicit workspace prefix.
    parts = value.removeprefix('./').split('/')
    require(all(re.fullmatch('[A-Za-z0-9_. -]+', part) and part not in ('.', '..') for part in parts))
    return checked(workspace.joinpath(*parts), missing=True)


def capture(path):
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and 0 < before.st_size <= LIMIT)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        raw = stream.read(LIMIT + 1)
        after = os.fstat(stream.fileno())
    def identity(info):
        return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    require(identity(before) == identity(opened) == identity(after) == identity(path.lstat()) and 0 < len(raw) <= LIMIT)
    return raw


def run():
    action = checked(Path(os.environ['GITHUB_ACTION_PATH']))
    require(action == Path(__file__).absolute().parent)
    source = checked(action.parents[2] / 'harness' / 'src')
    require(source.is_dir())
    sys.path.insert(0, str(source))
    from aau_harness import evaluate, run_ci
    from aau_harness.agent_bom import _parse_json

    workspace = checked(Path(os.environ['GITHUB_WORKSPACE']))
    require(workspace.is_dir())
    mode = os.environ.get('AAU_MODE', 'collect')
    pin, review_name = os.environ.get('AAU_SUITE_SHA256', ''), os.environ.get('AAU_REVIEW', DEFAULT_REVIEW)
    require(mode in ('collect', 'gate'))
    require((mode == 'collect' and not pin and review_name == DEFAULT_REVIEW)
            or (mode == 'gate' and re.fullmatch('[0-9a-f]{64}', pin)))
    timeout = float(os.environ.get('AAU_TIMEOUT', '30'))
    require(math.isfinite(timeout) and timeout > 0 and (mode == 'collect' or timeout <= 300))
    command = os.environ.get('AAU_ADAPTER_COMMAND', '')
    require(0 < len(command) <= 10000 and shlex.split(command) and '\x00' not in command)
    suite = local(workspace, os.environ.get('AAU_SUITE', ''))
    receipt_name = os.environ.get('AAU_RECEIPT', 'aau-agent-receipt.json')
    receipt = local(workspace, receipt_name)
    require(receipt != suite and not suite.is_relative_to(receipt) and not receipt.is_relative_to(suite))
    require(not receipt.exists() or receipt.is_file())
    require(not receipt.exists() or not suite.exists() or not os.path.samefile(receipt, suite))
    review = local(workspace, review_name) if mode == 'gate' else None
    if review is not None:
        require(not receipt.exists() and not review.exists() and receipt.parent.is_dir() and review.parent.is_dir())
        require(all(not p.is_relative_to(review) and not review.is_relative_to(p) for p in (suite, receipt)))
    output = checked(Path(os.environ['GITHUB_OUTPUT']))
    before = output.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1)
    require(all(output != p and (not p.exists() or not os.path.samefile(output, p)) for p in (suite, receipt)))
    require(review is None or not output.is_relative_to(review))
    flags = os.O_WRONLY | os.O_APPEND | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(output, flags), 'ab', buffering=0) as sink:
        require(os.path.samestat(before, os.fstat(sink.fileno())))
        raw = capture(suite)
        if mode == 'gate':
            require(hashlib.sha256(raw).hexdigest() == pin)
        value = evaluate.validate_suite(_parse_json(raw.decode('utf-8')))
        json.dumps(value, allow_nan=False)
        if mode == 'gate':
            require(len(value['cases']) <= 500 and len(value['suite_id']) <= 200
                    and all(c['scenario_id'].strip() and len(c['scenario_id']) <= 200 for c in value['cases']))
        public, _private = evaluate.evaluate_suite(value, evaluate.command_adapter(command, timeout), 'command')
        receipt_raw = (json.dumps(public, indent=2, sort_keys=True, allow_nan=False) + '\n').encode('utf-8')
        require(len(receipt_raw) <= LIMIT)
        values, code = {'receipt': receipt_name}, 0
        if mode == 'gate':
            receipt_pin = hashlib.sha256(receipt_raw).hexdigest()
            controls = {'suite_sha256': pin, 'receipt_sha256': receipt_pin}
            report = run_ci.export_run(raw, receipt_raw, out=review, **controls)
            require(run_ci.export_run(raw, receipt_raw, verify=review, **controls) == report)
            code = report['exit_code']
            require(type(code) is int and code in (0, 1))
            values.update(review=review_name, **{'suite-sha256': pin, 'receipt-sha256': receipt_pin, 'exit-code': code})
        else:
            receipt.parent.mkdir(parents=True, exist_ok=True)
        with receipt.open('xb' if mode == 'gate' else 'wb') as stream:
            stream.write(receipt_raw)
        payload = ''.join(f'{key}={value}\n' for key, value in values.items()).encode('utf-8')
        try:
            require(sink.write(payload) == len(payload))
        except Exception:
            os.ftruncate(sink.fileno(), before.st_size)
            raise
    return code


def main():
    try:
        with open(os.devnull, 'w') as silent, redirect_stdout(silent), redirect_stderr(silent):
            code = run()
    except Exception:
        print('AAU evaluation rejected; no verified gate result published.')
        return 2
    print('AAU evaluation collected; no deployment approval. Gate findings are retained when enabled.')
    return code


if __name__ == '__main__':
    raise SystemExit(main())
