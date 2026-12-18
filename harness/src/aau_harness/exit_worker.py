"""Fixed first-party worker entrypoint; no supplied commands, imports or networks."""

import importlib.util
import json
import os
from pathlib import Path
import sys


# -I excludes both the working directory and ambient PYTHONPATH. Load only this
# installed worker's sibling implementation, never a path from received data.
spec = importlib.util.spec_from_file_location('_aau_exit_storage', Path(__file__).with_name('exit_storage.py'))
storage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(storage)
PROTOCOL_VERSION = 'aau-exit-worker/1.0'


def main():
    raw = sys.stdin.buffer.read(storage.MAX_BYTES + 1)
    if not 1 <= len(raw) <= storage.MAX_BYTES:
        raise ValueError('worker request byte limit')
    request = storage._json(raw)
    if (not isinstance(request, dict)
            or set(request) != {'protocol_version', 'operation', 'workspace', 'as_of_s', 'fault'}
            or request['protocol_version'] != PROTOCOL_VERSION
            or request['operation'] not in storage.EXIT_FAULTS
            or not isinstance(request['workspace'], str)
            or type(request['as_of_s']) is not int or not 0 <= request['as_of_s'] <= 253_402_300_799
            or request['fault'] not in storage.EXIT_FAULTS[request['operation']]):
        raise ValueError('worker request contract invalid')
    operation, workspace, fault = request['operation'], Path(request['workspace']), request['fault']
    if operation == 'export':
        outcomes = storage.export_source(workspace, fault)
    elif operation == 'restore':
        outcomes = storage.restore_target(workspace, fault)
    else:
        outcomes = storage.resume_target(workspace, request['as_of_s'], fault)
    json.dump({'protocol_version': PROTOCOL_VERSION, 'operation': operation, 'pid': os.getpid(),
               'outcomes': outcomes}, sys.stdout, separators=(',', ':'))
    sys.stdout.write('\n')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as error:
        sys.stderr.write('Exit worker failed: ' + str(error)[:1000] + '\n')
        raise SystemExit(2)
