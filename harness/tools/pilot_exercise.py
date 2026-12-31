"""Build, replay and score a synthetic offline service review. Run from a trusted checkout."""
import argparse
from collections import Counter
from pathlib import Path
import re
import secrets
import sys


TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS.parent / 'src')]
from aau_harness.agent_bom import digest, rendered  # noqa: E402
from aau_harness.referral_review import _exact, _json, _pinned  # noqa: E402
import pilot_exercise_agreement as agreement  # noqa: E402
from pilot_exercise_cases import generate  # noqa: E402
from pilot_exercise_html import debrief, summary, worksheet  # noqa: E402
from pilot_exercise_scoring import ANSWERS, JUDGMENTS, score  # noqa: E402
from receive_workbook import _new_output, _parents, _read, _unlinked  # noqa: E402


CONTROL = 'evaluator/control.json'
RESPONSE = 'aau-pilot-response/1.0'
SHEET = ('index.html', 'cases.json', 'worksheet.json')
PUBLIC_SEED = digest(b'AAU synthetic public practice form / version 1')


def require(condition):
    if not condition:
        raise ValueError('exercise_rejected')


def read(path):
    _parents(path.absolute())
    return _read(path, 128_000)


def write_new(directory, files):
    target = _new_output(directory)
    target.mkdir(mode=0o700)
    for name, data in files.items():
        path = target / name
        if path.parent != target:
            path.parent.mkdir(exist_ok=True)
        with path.open('xb') as stream:
            stream.write(data)


def compare(directory, files):
    """Compare bytes of only the expected files. Reject extras without reading their contents."""
    _parents(directory.absolute())
    inventory = {'': set()}
    for name in files:
        top, _, leaf = name.partition('/')
        inventory[''].add(top)
        if leaf:
            inventory.setdefault(top, set()).add(leaf)
    for prefix, names in inventory.items():
        folder = directory / prefix
        require(_unlinked(folder.lstat()) and folder.is_dir())
        require({entry.name for entry in folder.iterdir()} == names)
    for name, data in files.items():
        require(_read(directory / name) == data)


def response(form, number, choices):
    return rendered({'schema': RESPONSE, 'form_sha256': form, 'round': number, 'judgments': choices})


def sheet_digest(files):
    return digest({name: digest(files['participant/' + name]) for name in SHEET})


def check_sheet(directory, expected):
    _parents(directory.absolute())
    require(_unlinked(directory.lstat()) and directory.is_dir())
    require({p.name for p in directory.iterdir()} == set(SHEET))
    require(sheet_digest({'participant/' + name: _read(directory / name) for name in SHEET}) == expected)


def materials(seed):
    require(isinstance(seed, str) and re.fullmatch('[0-9a-f]{64}', seed))
    cases, key, pairs = generate(seed)
    raw = rendered({'schema': 'aau-pilot-practice/1.0', 'synthetic': True, 'judgments': list(JUDGMENTS),
                    'cases': cases})
    form = digest(raw)
    files = {'participant/cases.json': raw,
             'participant/index.html': worksheet(cases, form),
             'participant/worksheet.json': response(form, 1, {c['case_id']: None for c in cases}),
             'evaluator/debrief.html': debrief(cases, key, pairs)}
    # Keep references, seed and pair membership outside the participant directory.
    files[CONTROL] = rendered({'schema': 'aau-pilot-exercise/1.0', 'seed': seed, 'key': key, 'pairs': pairs,
                               'sha256': {name: digest(data) for name, data in files.items()}})
    return files


def verify(kit, control_sha256):
    control = _pinned(read(kit / CONTROL), control_sha256, 'coordinator')
    files = materials(control['seed'])
    compare(kit, files)
    blank = _json(files['participant/worksheet.json'], 'worksheet')
    return control['key'], blank['form_sha256'], list(blank['judgments'])


def results(kit, control_pin, rounds):
    require(1 <= len(rounds) <= 5)
    key, form, identifiers = verify(kit, control_pin)
    counts, attempts, history = Counter(), [], []
    for number, raw in enumerate(rounds, 1):
        sheet = _json(raw, 'practice')
        _exact(sheet, {'schema', 'form_sha256', 'round', 'judgments'}, 'practice')
        require(sheet['schema'] == RESPONSE and sheet['form_sha256'] == form)
        require(type(sheet['round']) is int and sheet['round'] == number)
        choices = sheet['judgments']
        _exact(choices, set(identifiers), 'judgments')
        history.append(choices)
        for label in identifiers:
            if choices[label] is not None:
                counts[label] += 1
                attempts.append({'case_id': label, 'attempt': counts[label], 'judgment': choices[label]})
        if number == 1:
            initial = score(key, attempts)['first']

    report = score(key, attempts)
    rows = {row['case_id']: row for row in report['rows']}
    report['rows'] = [dict(rows[label], rounds=[sheet[label] for sheet in history]) for label in identifiers]
    for metrics, view in ((initial, 'entry'), (report['first'], 'first'), (report['latest'], 'latest')):
        metrics['by_reference'] = {}
        for expected in ANSWERS:
            answers = [row['rounds'][0] if view == 'entry' else row[view] for row in report['rows']
                       if row['expected'] == expected]
            metrics['by_reference'][expected] = {'numerator': answers.count(expected), 'denominator': len(answers)}
    entry_misses = [row for row in report['rows'] if row['rounds'][0] != row['expected']]
    report['entry_recovery'] = ({'numerator': sum(row['latest_status'] == 'correct' for row in entry_misses),
                                 'denominator': len(entry_misses)} if entry_misses else None)
    report.update(initial_round=initial, control_sha256=control_pin, form_sha256=form,
                  round_sha256=[digest(raw) for raw in rounds], synthetic=True)
    return {'report.json': rendered(report), 'review.html': summary(report),
            **{f'round-{i}.json': raw for i, raw in enumerate(rounds, 1)}}


def verify_result(kit, control_pin, result, result_pin):
    report = _pinned(read(result / 'report.json'), result_pin, 'result')
    hashes = report['round_sha256']
    require(type(hashes) is list and 1 <= len(hashes) <= 5)
    original = [read(result / f'round-{i}.json') for i in range(1, len(hashes) + 1)]
    compare(result, results(kit, control_pin, original))
    return report


def comparison(kit, control_pin, left, left_pin, right, right_pin):
    # Replay each original history; do not compare two unverified summary counts.
    report = agreement.build(verify_result(kit, control_pin, left, left_pin),
                             verify_result(kit, control_pin, right, right_pin))
    report.update(left_sha256=left_pin, right_sha256=right_pin)
    return report, {'report.json': rendered(report), 'review.html': agreement.render(report)}


def agreement_demo(directory):
    """Keep the public exercise key and two simulated histories outside the participant sheet."""
    target = _new_output(directory)
    target.mkdir(mode=0o700)
    kit = target / 'kit'
    files = materials(PUBLIC_SEED)
    write_new(kit, files)
    control_pin = digest(files[CONTROL])
    key, form, identifiers = verify(kit, control_pin)
    first = response(form, 1, dict.fromkeys(identifiers, 'supported'))
    corrections = {k: v if v != 'supported' else None for k, v in key.items()}
    sources = []
    for name, answers in (('left', corrections), ('right', key)):
        packets = results(kit, control_pin, [first, response(form, 2, answers)])
        write_new(target / name, packets)
        sources.extend([target / name, digest(packets['report.json'])])
    report, paired = comparison(kit, control_pin, *sources)
    write_new(target / 'comparison', paired)
    compare(target / 'comparison', paired)
    print(f'control_sha256={control_pin}')
    print(f'left_sha256={sources[1]}')
    print(f'right_sha256={sources[3]}')
    print('Teaching controls only. The second round deliberately uses the reference answers.')
    return report


def report_agreement(report):
    for title, view in (('First round', report['initial_round']), ('Latest per case', report['latest'])):
        print(f"{title}: {view['both_decided']}/20 jointly decided; "
              f"{view['agree_correct']} agreed correctly, {view['agree_wrong']} agreed incorrectly; "
              f"{view['joint_missed_defects']}/10 defects cleared by both.")
    print('Synthetic judgments only. Agreement does not establish correctness or independence.')


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error('repeated argument')
        setattr(namespace, self.dest, values)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='task', required=True)
    sheet = commands.add_parser('verify-sheet', allow_abbrev=False)
    sheet.add_argument('participant', type=Path)
    sheet.add_argument('--sheet-sha256', action=Once, required=True)
    demo = commands.add_parser('agreement-demo', allow_abbrev=False)
    demo.add_argument('--out', action=Once, type=Path, required=True)
    for name in ('prepare', 'verify', 'score', 'verify-result', 'compare', 'verify-comparison'):
        command = commands.add_parser(name, allow_abbrev=False)
        if name == 'prepare':
            command.add_argument('--public-practice', action='store_true',
                                 help='reproduce the fixed public teaching form, not a fresh assignment')
        if name != 'prepare':
            command.add_argument('kit', type=Path)
            command.add_argument('--control-sha256', action=Once, required=True)
        if name == 'score':
            command.add_argument('--round', dest='rounds', type=Path, action='append', required=True)
        if name == 'verify-result':
            command.add_argument('result', type=Path)
            command.add_argument('--result-sha256', action=Once, required=True)
        if name in ('compare', 'verify-comparison'):
            for side in ('left', 'right'):
                command.add_argument(side, type=Path)
                command.add_argument(f'--{side}-sha256', action=Once, required=True)
            if name == 'verify-comparison':
                command.add_argument('result', type=Path)
        if name in ('prepare', 'score', 'compare'):
            command.add_argument('--out', action=Once, type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.task == 'agreement-demo':
            report_agreement(agreement_demo(args.out))
            return 0
        if args.task in ('compare', 'verify-comparison'):
            report, files = comparison(args.kit, args.control_sha256, args.left, args.left_sha256,
                                       args.right, args.right_sha256)
            if args.task == 'compare':
                destination = _new_output(args.out)
                require(all(not destination.is_relative_to(p.resolve(strict=True))
                            for p in (args.kit, args.left, args.right)))
                write_new(destination, files)
            else:
                destination = args.result
            compare(destination, files)
            report_agreement(report)
            return 0
        if args.task == 'prepare':
            files = materials(PUBLIC_SEED if args.public_practice else secrets.token_hex(32))
            pin = digest(files[CONTROL])
            write_new(args.out, files)
            verify(args.out, pin)
            print(f'control_sha256={pin}')
            print(f'sheet_sha256={sheet_digest(files)}')
            if args.public_practice:
                print('Fixed public teaching form. Not a fresh or independent assessment.')
            print('20 synthetic records. Share only participant/. Keep the pin and evaluator/ separately.')
            return 0
        if args.task == 'verify-sheet':
            check_sheet(args.participant, args.sheet_sha256)
            print('Three participant files match the supplied sheet pin. Source authenticity not assessed.')
            return 0
        if args.task == 'verify':
            verify(args.kit, args.control_sha256)
            print('20 synthetic records and both views reproduced. Not proof of independent assessment.')
            return 0
        if args.task == 'score':
            require(1 <= len(args.rounds) <= 5)
            require(not _new_output(args.out).is_relative_to(args.kit.resolve(strict=True)))
            packets = results(args.kit, args.control_sha256, [read(path) for path in args.rounds])
            pin = digest(packets['report.json'])
            write_new(args.out, packets)
            report = verify_result(args.kit, args.control_sha256, args.out, pin)
            print(f'result_sha256={pin}')
        else:
            report = verify_result(args.kit, args.control_sha256, args.result, args.result_sha256)
        print(f"First round: {report['initial_round']['correct']}/20; "
              f"first response per case: {report['first']['correct']}/20; "
              f"latest: {report['latest']['correct']}/20. Synthetic practice only.")
        return 0
    except (KeyError, ValueError, TypeError, OverflowError, RecursionError, OSError):
        print('Exercise rejected. Check retained pins, exact kit, round sequence and new output path. '
              'Do not use partial output.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
