"""Prepare receiving controls from the installed registry. No packet is opened or verified."""

import argparse
import json
import sys

from .inspect_pack import DIAGNOSTICS, PROFILES
from .openacr_yaml import VERSION as YAML_VERSION


BOUNDARY = (
    'Guide only. No evidence inspected or verified. Select the expected profile independently. '
    'Replace PATH_TO_PACK with the complete folder. Obtain each required SHA-256 from separate '
    'trusted records, never from an unexpected delivery. Do not drop requirements after a rejection.'
)


def _entry(profile, require_budget):
    base, versions, _, kind, _, document = PROFILES[profile]
    route = DIAGNOSTICS.get(profile)
    source = route.source if route else None
    pinned = kind == 'accessibility' or route is not None
    parser = profile in ('openacr-review', 'accessibility-claims')
    command = ['aau', 'inspect-pack', 'PATH_TO_PACK', '--expect', profile]
    if pinned:
        command.extend(['--plan-sha256', 'EXPECTED_PLAN_SHA256'])
    if source:
        command.extend(['--source-sha256', 'EXPECTED_SOURCE_SHA256'])
    if require_budget:
        command.append('--require-budget')
    return {'profile': profile, 'pack_versions': [f'{base}/{version}' for version in versions],
            'plan_required': pinned, 'source_member': source, 'budget_supported': kind == 'review',
            'budget_required': require_budget, 'optional_parser_required': parser,
            'parser_requirement': f'PyYAML=={YAML_VERSION}' if parser else None,
            'read_after_verification': document, 'verification_argv': command}


def guide(profile=None, *, require_budget=False):
    if profile is not None and profile not in PROFILES:
        raise ValueError('Unknown profile. Run aau intake-guide to list the installed profiles.')
    if require_budget and (profile is None or PROFILES[profile][3] != 'review'):
        raise ValueError('--require-budget needs one specific profile that supports a candidate budget.')
    selected = [profile] if profile else sorted(PROFILES)
    return {'guide_version': 'aau-intake-guide/1.0', 'verification_status': 'not_performed',
            'profile_count': len(selected), 'profiles': [_entry(name, require_budget) for name in selected],
            'boundary': BOUNDARY}


def _notes(entry):
    if entry['plan_required']:
        yield 'receiving plan SHA-256'
    if entry['source_member']:
        yield 'original source SHA-256 (' + entry['source_member'] + ')'
    if entry['parser_requirement']:
        yield f"separately approved {entry['parser_requirement']} required for inspection"
    if entry['budget_supported']:
        yield 'budget required' if entry['budget_required'] else 'supports --require-budget'


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau intake-guide', description=__doc__, allow_abbrev=False)
    parser.add_argument('profile', nargs='?', help='expected profile ID; omit to list installed choices')
    parser.add_argument('--require-budget', action='store_true', help='include a required candidate budget for a policy review')
    parser.add_argument('--json', action='store_true', help='emit machine-readable requirements and argument templates')
    args = parser.parse_args(argv)
    try:
        report = guide(args.profile, require_budget=args.require_budget)
    except ValueError as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
        return 0
    if not args.profile:
        print(f"{report['profile_count']} installed inspection profiles")
        for entry in report['profiles']:
            print(f"{entry['profile']}: " + ('; '.join(_notes(entry)) or 'no additional inspection flags'))
        print('For a command template: aau intake-guide PROFILE')
    else:
        entry, = report['profiles']
        print('Accepted packet versions: ' + ', '.join(entry['pack_versions']))
        for note in _notes(entry):
            print('- ' + note)
        print('After verification, review: ' + entry['read_after_verification'])
        print('Command template: ' + ' '.join(entry['verification_argv']))
    print(BOUNDARY)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
