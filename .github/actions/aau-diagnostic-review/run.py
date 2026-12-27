"""Receiver-owned, isolated diagnostic Action; received bytes are never executable."""

from contextlib import ExitStack, redirect_stderr, redirect_stdout
import os
from pathlib import Path
import re
import stat
import sys


def require(condition):
    if not condition:
        raise ValueError('diagnostic_action_rejected')


def checked(path, *, directory=True, missing=False):
    require(path.is_absolute() and '..' not in path.parts)
    for ancestor in reversed(path.parents):
        require(not ancestor.is_symlink() and ancestor.is_dir())
    require(not path.is_symlink())
    if missing and not path.exists():
        return path
    require(path.is_dir() if directory else path.is_file())
    return path


def relative(workspace, value, *, missing=False):
    require(isinstance(value, str) and 0 < len(value) <= 500 and '\\' not in value)
    parts = value.split('/')
    require(all(re.fullmatch(r'[A-Za-z0-9_.-]+', part) and part not in ('.', '..') for part in parts))
    return checked(workspace.joinpath(*parts), missing=missing)


def sink(stack, name):
    path = checked(Path(os.environ[name]), directory=False)
    before = path.stat()
    flags = os.O_WRONLY | os.O_APPEND | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    stream = stack.enter_context(os.fdopen(os.open(path, flags), 'ab', buffering=0))
    opened = os.fstat(stream.fileno())
    require(stat.S_ISREG(opened.st_mode) and (opened.st_dev, opened.st_ino) == (before.st_dev, before.st_ino))
    return path, stream, opened.st_size, (opened.st_dev, opened.st_ino)


def run():
    action = checked(Path(os.environ['GITHUB_ACTION_PATH']))
    require(action == Path(__file__).absolute().parent)
    source = checked(action.parents[2] / 'harness' / 'src')
    sys.path.insert(0, str(source))
    from aau_harness.evidence_ci_diagnostics import PINS, export_diagnostic

    workspace = checked(Path(os.environ['GITHUB_WORKSPACE']))
    mode, profile = os.environ.get('AAU_DIAG_MODE', 'export'), os.environ.get('AAU_DIAG_PROFILE', '')
    require(mode in ('export', 'verify') and profile in PINS)
    # An unset workflow variable expands to the empty string. Never let a
    # missing transfer pin silently change the receiver's transport choice.
    transport = os.environ.get('AAU_DIAG_TRANSPORT', 'native')
    bag_pin = os.environ.get('AAU_DIAG_BAG_TAGMANIFEST_SHA256', '')
    require((transport == 'native' and not bag_pin)
            or (transport == 'bag' and re.fullmatch('[0-9a-f]{64}', bag_pin)))
    names = {name for pins in PINS.values() for name in pins}
    controls = {name: os.environ.get('AAU_DIAG_' + name.upper(), '') for name in names}
    controls = {name: value for name, value in controls.items() if value}
    require(set(controls) == set(PINS[profile]) and all(re.fullmatch('[0-9a-f]{64}', value) for value in controls.values()))
    packet = relative(workspace, os.environ.get('AAU_DIAG_PACKET', ''))
    presentation = relative(workspace, os.environ.get('AAU_DIAG_PRESENTATION', ''), missing=mode == 'export')
    require(not packet.is_relative_to(presentation) and not presentation.is_relative_to(packet)
            and (mode == 'verify' or not presentation.exists()))
    with ExitStack() as stack:
        output, summary = sink(stack, 'GITHUB_OUTPUT'), sink(stack, 'GITHUB_STEP_SUMMARY')
        require(output[3] != summary[3] and all(not item[0].is_relative_to(base)
                for item in (output, summary) for base in (packet, presentation)))
        options = dict(profile=profile, controls=controls, bag_tagmanifest_sha256=bag_pin or None)
        if mode == 'export':
            created = export_diagnostic(packet, out=presentation, **options)
        report = export_diagnostic(packet, verify=presentation, **options)
        require(mode == 'verify' or created == report)
        if transport == 'bag':
            require(report['transport']['tagmanifest_sha256'] == bag_pin
                    and report['transport']['status'] == 'transport_fixity_verified')
        else:
            require('transport' not in report)
        code, counts = report['exit_code'], report['counts']
        require(type(code) is int and code in (0, 1)
                and all(type(counts[k]) is int and counts[k] >= 0 for k in ('tests', 'failures', 'errors'))
                and counts['tests'] > 0 and counts['failures'] + counts['errors'] <= counts['tests']
                and code == int(bool(counts['failures'] or counts['errors'])))
        values = {'exit-code': code, 'checks': counts['tests'], 'failures': counts['failures'], 'errors': counts['errors']}
        output_text = ''.join(f'{name}={value}\n' for name, value in values.items()).encode('ascii')
        summary_text = ('# AAU diagnostic review\n\n'
                        f'Verified exit: {code}. Checks: {counts["tests"]}. '
                        f'Findings: {counts["failures"]}. Unresolved: {counts["errors"]}.\n\n'
                        'Recorded diagnostics only; approval is not assessed.\n').encode('ascii')
        try:
            for item, payload in ((summary, summary_text), (output, output_text)):
                require(item[1].write(payload) == len(payload))
        except Exception:
            # Runner command files are private to this step. Do not leave partial
            # successful fields if publication fails after native verification.
            for item in (output, summary):
                try:
                    os.ftruncate(item[1].fileno(), item[2])
                except OSError:
                    pass
            raise
    return code


def main():
    try:
        with open(os.devnull, 'w') as silent, redirect_stdout(silent), redirect_stderr(silent):
            code = run()
    except Exception:
        print('AAU diagnostic review rejected.')
        return 2
    print('AAU diagnostic review replay verified; not approval.')
    return code


if __name__ == '__main__':
    raise SystemExit(main())
