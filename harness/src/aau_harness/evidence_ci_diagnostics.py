"""Project independently replayed diagnostics into CI without inventing acceptance criteria."""

from collections import Counter
import json
from pathlib import Path

from .agent_bom import MAX_JSON_BYTES, digest, rendered
from .evidence_ci import _counts, _render_junit
from .inspect_pack import InspectionError, _capture
from .intake_review import _sha


PINS = {'exposure-review': ('plan_sha256',),
        'outcome-monitor': ('plan_sha256', 'outcomes_sha256'),
        'outcome-revision': ('request_sha256',),
        'grader-exposure': ('exposure_plan_sha256', 'judgments_sha256'),
        'case-mix': ('request_sha256',)}
BOUNDARY = (
    'Mechanical diagnostic checks, not independent samples or policy gates. A failure is a recorded '
    'finding to investigate, not proof of a defect or misconduct. An error signals unavailable or '
    'unresolved evidence; neither is skipped. Keep the command exit: 0 no recorded flags, 1 valid '
    'diagnostic with flags, 2 rejected input or presentation. A dashboard cannot enforce job status. '
    'Counts can overlap and repeat across cutoffs. Conditional ranges are not confidence intervals. '
    'No authenticity, independent holdout, real-world accuracy, approval or compliance is established. '
    'Keep complete source packets, independent controls and the trusted harness for replay. Filenames, '
    'hashes and small groups can be sensitive. Nothing is anonymized or authorized for publication.'
)
BAG_BOUNDARY = (
    'Transport fixity and native replay concern the same bounded captured payload. Retain the original '
    'bag and independently approved transfer and native control pins for replay. Neither matching '
    'bytes nor this receipt authenticates the sender, establishes approval or permits disclosure. '
    'No payload code, HTML or network retrieval is executed. Capture is not an atomic snapshot.'
)


def _reject():
    raise InspectionError('diagnostic_ci_rejected')


def _replay(profile, files, dirs, controls):
    """Use native generators on exactly the bytes we hash. Never open source paths a second time."""
    from . import case_mix, exposure_review, grader_exposure, outcome_monitor, outcome_revision

    def members(prefix):
        return {k.removeprefix(prefix): v for k, v in files.items() if k.startswith(prefix)}

    if profile == 'exposure-review':
        folders = {'history'}
        result, expected = exposure_review._payloads(files['plan.json'], files['current.json'],
                                                     members('history/'), controls['plan_sha256'])
    elif profile == 'outcome-monitor':
        folders = set()
        result, expected = outcome_monitor._payloads(files['plan.json'], files['outcomes.json'], **controls)
    elif profile == 'outcome-revision':
        folders = set(outcome_revision.SIDES)
        result, expected = outcome_revision._payloads(files['request.json'], members('before/'),
                                                      members('after/'), **controls)
    elif profile == 'grader-exposure':
        folders = set(grader_exposure.DIRECTORIES)
        result, expected = grader_exposure._payloads(members('exposure/'), members('grader/'), **controls)
    elif profile == 'case-mix':
        folders = set(case_mix.ARMS)
        result, expected = case_mix._payloads(files['request.json'], members('baseline/'),
                                              members('candidate/'), **controls)
    else:
        _reject()
    if files != expected or set(dirs) != folders:
        _reject()
    return result


def _case(name, value, *, unknown=False):
    outcome = ('error' if unknown else 'failure') if value else 'passed'
    message = {'error': 'Unavailable or unresolved evidence.', 'failure': 'Recorded finding requires review.',
               'passed': 'No recorded finding on this check.'}[outcome]
    return {'name': name, 'outcome': outcome, 'message': message, 'count': int(value)}


def _suite(name, cases):
    return {'name': name, 'counts': _counts(cases), 'cases': cases}


def _exposure(review):
    counts = review['counts']
    cases = [_case(k, counts[k]) for k in ('exact_overlap', 'family_overlap', 'calibration_overlap')]
    cases.extend(_case(k, counts[k], unknown=True)
                 for k in ('missing_history', 'unknown_families', 'unobserved_declarations'))
    cases.extend(_case('no_' + split + '_items', not counts[split], unknown=True)
                 for split in ('validation', 'calibration'))
    return _suite('exposure', cases)


def _monitor(review, side, suites):
    summaries = []
    for i, check in enumerate(review['checkpoints'], 1):
        name = f'{side}-{i:04d}'
        cases = [_case(k, check[k]) for k in ('overturned', 'late')]
        cases.extend(_case(k, check[k], unknown=True) for k in ('pending', 'overdue', 'unlinked_events'))
        suites.append(_suite(name, cases))
        summaries.append({'suite': name, **{k: v for k, v in check.items() if k != 'rows'}})
    return summaries


def _grader(review, native, suites):
    # Do not sum strata, declared groups or per-criterion percentages: the same
    # observation can appear many times. Include calibration in the native flags.
    observations = native['observations']
    reasons = Counter(reason for row in observations for reason in row['review_reasons'])
    cases = [_case(k, reasons[k]) for k in ('false_pass', 'false_failure')]
    cases.extend([_case('unresolved_reference', reasons['reference_disputed'] + reasons['reference_unreviewed'],
                        unknown=True),
                  _case('undecided_judgment', reasons['grader_missing'] + reasons['grader_abstain'], unknown=True)])
    suites.append(_suite('grader-all-splits', cases))
    # Names and group membership need not be published to show a vanishing denominator.
    rows = []
    for i in range(len(review['strata']['all'])):
        for name in ('all', 'known_overlap', 'unknown', 'no_declared_overlap'):
            scope = review['strata'][name][i]
            rows.append({'scope': i + 1, 'stratum': name, 'planned': scope['planned_items'],
                         'agreement': scope['agreement_on_paired_decisions'],
                         'false_passes': scope['false_passes'], 'false_failures': scope['false_failures']})
    return rows


def _case_mix(review, suites):
    # These are two diagnostic questions, not separate counts of every view of
    # the same regression or gap. Never pool uncertain memberships into people.
    parts = review.get('decomposition')
    unavailable_cells = sum(any(cell[side]['coverage'] != 'coverage_met' or cell[side]['unknown']
                                or cell[side]['possible_additional_cases']
                                or cell[side]['complete_cases'] < cell[side]['cases']
                                for side in ('baseline', 'candidate')) for cell in review['cells'])
    regressed = bool(review['declining_cells'] or review['raw']['direction'] == 'decrease'
                     or review['standardized']['direction'] == 'decrease')
    unavailable = bool(any(review['incomplete_cases'].values())
                       or any(review['standardized'][side]['value'] is None for side in ('baseline', 'candidate'))
                       or parts is not None and parts['status'] == 'withheld')
    suites.append(_suite('case-mix', [_case('recorded-regression', regressed),
                                    _case('unavailable-evidence', unavailable, unknown=True)]))
    return {**{key: review[key] for key in ('raw', 'standardized', 'reversal', 'total_weight',
                                           'incomplete_cases', 'coverage', 'shared_scenario_fingerprints')},
            'cells': {'total': len(review['cells']), 'declining': review['declining_cells'],
                      'unavailable': unavailable_cells},
            # Omit the native per-cell decomposition: its coordinates are supplied labels.
            'decomposition': ({key: parts[key] for key in
                               ('method', 'status', 'reasons', 'within_cell', 'composition', 'raw_change')}
                              if parts is not None else None)}


def _project(profile, review, files):
    suites, summary = [], {}
    # Nested reports are used only after byte-for-byte native regeneration from the same capture.
    if profile in ('exposure-review', 'grader-exposure'):
        exposure = review if profile == 'exposure-review' else json.loads(files['exposure/report.json'])
        suites.append(_exposure(exposure))
        summary['exposure'] = exposure['counts']
        if profile == 'grader-exposure':
            summary['validation'] = _grader(review, json.loads(files['grader/report.json']), suites)
    elif profile == 'outcome-monitor':
        summary['monitoring'] = _monitor(review, 'monitor', suites)
    elif profile == 'outcome-revision':
        history = []
        for i, c in enumerate(review['checkpoints'], 1):
            name = f'history-{i:04d}'
            suites.append(_suite(name, [_case('changed-visible-records', c['added_events'] + c['removed_events'])]))
            history.append({'suite': name, 'cutoff_s': c['cutoff_s'], 'added': c['added_events'],
                            'removed': c['removed_events'], 'affected_decisions': len(c['changed_rows'])})
        summary['history'] = history
        summary['monitoring'] = []
        for side in ('before', 'after'):
            summary['monitoring'].extend(_monitor(json.loads(files[f'{side}/report.json']), side, suites))
    elif profile == 'case-mix':
        summary['case_mix'] = _case_mix(review, suites)
    counts = _counts([case for suite in suites for case in suite['cases']])
    if (not counts['tests'] or len({s['name'] for s in suites}) != len(suites)
            or review['exit_code'] != int(bool(counts['failures'] or counts['errors']))):
        _reject()
    return suites, counts, summary


def _fraction(value):
    return f"{value['numerator']}/{value['denominator']}" if value['denominator'] else 'undefined'


def _case_mix_markdown(review):
    def rate(bounds, delta=False):
        unit = ' pp' if delta else '%'
        if bounds['value'] is not None:
            return f'{100 * bounds["value"]:.6g}{unit}'
        return f'{100 * bounds["lower"]:.6g} to {100 * bounds["upper"]:.6g}{unit} (unknown)'

    def cohort(bounds):
        low, high = bounds['successes'], bounds['cases'] - bounds['failures']
        successes = str(low) if low == high else f'{low} to {high}'
        return f'{successes}/{bounds["cases"]} ({rate(bounds)})'

    lines = ['', '## Raw and fixed case mix', '',
             'One case counts once within each cohort. Shared cases do not become independent samples. '
             'The two checks are unions of recorded regressions and unavailable evidence, not counts '
             'of people or separate votes from raw, fixed and cell-level views.', '',
             '| Measure | Baseline | Candidate | Change (percentage points) | Direction |',
             '|---|---:|---:|---:|---|']
    for label, pair, formatter in (('Raw inventory', review['raw'], cohort),
                                    ('Fixed reference mix', review['standardized'], rate)):
        lines.append(f'| {label} | {formatter(pair["baseline"])} | {formatter(pair["candidate"])} | '
                     f'{rate(pair["delta"], True)} | {pair["direction"]} |')
    cells, incomplete = review['cells'], review['incomplete_cases']
    lines.extend(['', f'Declared cells: {cells["total"]}; declining: {cells["declining"]}; '
                  f'unavailable: {cells["unavailable"]}. Each affected cell counts once per category; '
                  'these categories can overlap. Possible memberships are not summed.',
                  f'Incomplete cases: baseline {incomplete["baseline"]}; candidate {incomplete["candidate"]}. '
                  f'Shared declared scenario fingerprints: {review["shared_scenario_fingerprints"]}.',
                  'Raw/fixed reversal: ' + ('recorded.' if review['reversal'] else 'not established.'),
                  '', '## Decomposition of the raw change', ''])
    parts = review['decomposition']
    if parts is not None and parts['status'] == 'computed':
        lines.extend(['Midpoint shares and rates, not the chosen reference weights. '
                      'This is an accounting identity, not causal attribution.', '',
                      '| Contribution | Exact rate fraction | Percentage points |', '|---|---:|---:|'])
        for key, label in (('within_cell', 'Within-cell rates'), ('composition', 'Case composition'),
                           ('raw_change', 'Raw change')):
            quantity = parts[key]
            lines.append(f'| {label} | {_fraction(quantity)} | {100 * quantity["value"]:.6g} |')
    else:
        lines.append('Decomposition withheld; unknown or unsupported inputs are not zero contributions.')
        if parts is not None:
            lines.append('Native reasons: ' + ', '.join(parts['reasons']) + '.')
    lines.extend(['', 'Fixed weighting and decomposition do not establish population representativeness, '
                  'causal improvement, fairness or approval. Missing cells retain their reference weight. '
                  'Bounds are not confidence intervals or necessarily jointly attainable.'])
    return lines


def _markdown(report):
    summary = report['summary']
    lines = ['# Diagnostic review', '', f"Profile: `{report['profile']}`. Native exit: **{report['exit_code']}**.",
             '', 'These are recorded findings, not an approval decision.', '',
             '| Check set | Checks | Findings | Unavailable |', '|---|---:|---:|---:|']
    for suite in report['suites']:
        n = suite['counts']
        lines.append(f"| {suite['name']} | {n['tests']} | {n['failures']} | {n['errors']} |")
    if 'transport' in report:
        transport = report['transport']
        lines.extend(['', '## Verified transfer', '',
                      f"Transport: `{transport['status']}`. Independently retained tag-manifest SHA-256: "
                      f"`{transport['tagmanifest_sha256']}`.", '', BAG_BOUNDARY])
    if 'history' in summary:
        lines.extend(['', '## Changed visible evidence', '', 'A replacement counts as one removal and one addition.',
                      '', '| Cutoff (s) | Added | Removed | Affected decisions |', '|---:|---:|---:|---:|'])
        for row in summary['history']:
            lines.append(f"| {row['cutoff_s']} | {row['added']} | {row['removed']} | {row['affected_decisions']} |")
    if 'monitoring' in summary:
        lines.extend(['', '## All monitoring checkpoints', '',
                      'Unknown outcomes are not successes. Bounds assume the recorded judgments are meaningful.',
                      '', '| Set | Cutoff (s) | Overturned/reviewed | Possible errors | Unknown | Pending | Overdue | Late | Unlinked |',
                      '|---|---:|---:|---:|---:|---:|---:|---:|---:|'])
        for c in summary['monitoring']:
            b = c['error_count_bounds']
            span = str(b['lower']) if b['lower'] == b['upper'] else f"{b['lower']} to {b['upper']}"
            lines.append(f"| {c['suite']} | {c['cutoff_s']} | {_fraction(c['observed_error_fraction'])} | "
                         f"{span} of {b['denominator']} | {c['unknown']} | {c['pending']} | {c['overdue']} | "
                         f"{c['late']} | {c['unlinked_events']} |")
    if 'exposure' in summary:
        lines.extend(['', '## Declared exposure', '', '| Measure | Count |', '|---|---:|'])
        lines.extend(f"| {k.replace('_', ' ')} | {v} |" for k, v in sorted(summary['exposure'].items()))
    if 'validation' in summary:
        lines.extend(['', '## Validation by exposure', '',
                      'Scope numbers index the full validation scopes starting at 1. Groups can overlap. '
                      'Agreement uses paired decisions only. Exclusions do not correct errors. '
                      'The grader checks above include calibration, too.',
                      '', '| Scope | Stratum | Planned | Agreed/paired | False passes | False failures |',
                      '|---:|---|---:|---:|---:|---:|'])
        for s in summary['validation']:
            lines.append(f"| {s['scope']} | {s['stratum'].replace('_', ' ')} | {s['planned']} | "
                         f"{_fraction(s['agreement'])} | {s['false_passes']} | {s['false_failures']} |")
    if 'case_mix' in summary:
        lines.extend(_case_mix_markdown(summary['case_mix']))
    return '\n'.join([*lines, '', BOUNDARY, '']).encode()


def export_diagnostic(directory, *, profile, controls, out=None, verify=None, bag_tagmanifest_sha256=None):
    if (profile not in PINS or set(controls) != set(PINS[profile])
            or not all(_sha(value) for value in controls.values()) or (out is None) == (verify is None)
            or bag_tagmanifest_sha256 is not None and not _sha(bag_tagmanifest_sha256)):
        _reject()
    target = out if out is not None else verify
    if (target.resolve().is_relative_to(directory.resolve())
            or out is not None and (out.exists() or out.is_symlink())):
        _reject()
    transport = None
    if bag_tagmanifest_sha256 is None:
        files, dirs = _capture(directory)
    else:
        from .evidence_bag import _verified_payload

        bag, files, dirs = _verified_payload(directory, tagmanifest_sha256=bag_tagmanifest_sha256)
        # Replay only this already-verified capture, never reopen the bag's data/ tree.
        transport = {key: bag[key] for key in ('status', 'tagmanifest_sha256', 'payload_file_count',
                                             'payload_byte_count', 'decision_status', 'human_review_required')}
        transport['boundary'] = BAG_BOUNDARY
    review = _replay(profile, files, dirs, controls)
    suites, counts, summary = _project(profile, review, files)
    report = {'report_version': 'aau-diagnostic-ci/1.0', 'mode': 'diagnostic', 'profile': profile,
              'status': review['status'], 'exit_code': review['exit_code'],
              'controls': dict(sorted(controls.items())), 'native_report_sha256': digest(files['report.json']),
              'source_files_sha256': {n: digest(b) for n, b in sorted(files.items())},
              'source_directories': sorted(dirs), 'suites': suites, 'counts': counts,
              'summary': summary, 'boundary': BOUNDARY, 'approval': 'not_assessed',
              'implementation_sha256': {n: digest(Path(__file__).with_name(n).read_bytes()) for n in
                                        ('evidence_ci.py', 'evidence_ci_diagnostics.py', 'inspect_pack.py')}}
    if transport is not None:
        report['transport'] = transport
        report['implementation_sha256']['evidence_bag.py'] = digest(Path(__file__).with_name('evidence_bag.py').read_bytes())
    data = {'report.json': rendered(report), 'junit.xml': _render_junit(report), 'summary.md': _markdown(report)}
    data['manifest.json'] = rendered({'presentation_version': 'aau-diagnostic-ci-bundle/1.0',
                                     'files_sha256': {n: digest(b) for n, b in sorted(data.items())}})
    if any(len(b) > MAX_JSON_BYTES for b in data.values()):
        _reject()
    if verify is not None:
        saved, folders = _capture(verify)
        if folders or saved != data:
            _reject()
    else:
        out.mkdir(parents=True, exist_ok=False)
        for name, content in data.items():
            with (out / name).open('xb') as stream:
                stream.write(content)
    return report
