"""Synthetic exposure strata: excluded grader errors are not corrected errors."""

from copy import deepcopy
from pathlib import Path
import tempfile

from .agent_bom import digest, rendered
from .grader_demo import example_inputs


VARIANTS = ('complete-separated', 'selective-exclusion', 'exposed-correct',
            'missing-history', 'unknown-family', 'reordered-plan')


def _inputs(variant):
    if variant not in VARIANTS:
        raise ValueError('unknown_grader_exposure_demo_variant')
    current, reference, candidates = example_inputs()
    judgments = deepcopy(candidates['group-blind'])
    if variant == 'complete-separated':
        for row in reference['rows']:
            if row['verdict'] in ('disputed', 'unreviewed'):
                row['verdict'] = 'pass'
        current['reference_sha256'] = digest(rendered(reference))
        judgments = {**candidates['exact-on-decided'], 'rows': deepcopy(reference['rows'])}
    if variant == 'reordered-plan':
        current['items'].reverse()

    exposed = ({'case-06', 'case-07'} if variant in ('selective-exclusion', 'reordered-plan') else
               {'case-02', 'case-03'} if variant == 'exposed-correct' else set())
    historical = deepcopy(current)
    historical['reference_basis'] = 'Constructed historical inventory only; no actual publication or use established.'
    historical['reference_sha256'] = digest(b'Synthetic prior reference fingerprint; no historical labels supplied.')
    aliases = {}
    for item in historical['items']:
        original = item['item_id']
        aliases[original] = 'prior-' + original
        item['item_id'] = aliases[original]
        if original not in exposed:
            item['evidence_sha256'] = digest(('Synthetic distinct historical example ' + original).encode())
    for group in historical['groups']:
        group['item_ids'] = [aliases[identity] for identity in group['item_ids']]
    families = {}
    for item in [*current['items'], *historical['items']]:
        fingerprint = item['evidence_sha256']
        if fingerprint not in families:
            families[fingerprint] = f'synthetic-family-{len(families):03}'
    if variant == 'unknown-family':
        unknown = next(row['evidence_sha256'] for row in current['items'] if row['item_id'] == 'case-06')
        del families[unknown]
    history_raw = rendered(historical)
    plan = {'plan_version': 'aau-exposure-plan/1.0', 'current_plan_sha256': digest(rendered(current)),
            'history': [{'slot': 'public-v1', 'use': 'public', 'plan_sha256': digest(history_raw)}],
            'families': [{'evidence_sha256': key, 'family': value} for key, value in families.items()]}
    history = {} if variant == 'missing-history' else {'public-v1.json': history_raw}
    return plan, current, reference, judgments, history


def create_demo(directory):
    from .exposure_review import create_pack as create_exposure, verify_pack as verify_exposure
    from .grader_exposure import create_pack, verify_pack
    from .grader_pack import create_grader_pack, verify_grader_pack

    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        raise ValueError('grader_exposure_demo_output_already_exists')
    directory.mkdir(parents=True, exist_ok=False)
    commands = []
    for variant in VARIANTS:
        plan, current, reference, judgments, history = _inputs(variant)
        raw, current_raw, judgments_raw = rendered(plan), rendered(current), rendered(judgments)
        current_pin = digest(current_raw)
        pins = {'exposure_plan_sha256': digest(raw), 'judgments_sha256': digest(judgments_raw)}
        with tempfile.TemporaryDirectory(prefix='aau-grader-exposure-demo-') as temporary:
            work = Path(temporary)
            (work / 'history').mkdir()
            for name, content in history.items():
                with (work / 'history' / name).open('xb') as stream:
                    stream.write(content)
            exposure = create_exposure(raw, current_raw, work / 'history', work / 'exposure',
                                       plan_sha256=pins['exposure_plan_sha256'])
            grader = create_grader_pack(current_raw, rendered(reference), judgments_raw,
                                       work / 'grader', plan_sha256=current_pin)
            if (exposure != verify_exposure(work / 'exposure', plan_sha256=pins['exposure_plan_sha256'])
                    or grader != verify_grader_pack(work / 'grader', plan_sha256=current_pin)):
                raise ValueError('grader_exposure_demo_native_replay_mismatch')
            packet = directory / variant
            report = create_pack(work / 'exposure', work / 'grader', packet, **pins)
            expected = int(variant != 'complete-separated')
            if (report['exposure_exit_code'] != expected or report['exit_code'] != expected
                    or report['grader_review_required'] is not bool(expected)
                    or report != verify_pack(packet, **pins)):
                raise ValueError('grader_exposure_demo_result_or_replay_mismatch')
        commands.append(f'aau grader-exposure verify {variant} '
                        f'--exposure-plan-sha256 {pins["exposure_plan_sha256"]} '
                        f'--judgments-sha256 {pins["judgments_sha256"]}  # exit {expected}')
    guide = [
        'Exposure strata do not make excluded grader errors disappear.', '',
        'Six constructed fixtures retain two calibration items and eight validation items under one criterion.',
        'The assisted-channel group contains case-06 and case-07. All complete native packets remain',
        'under exposure/ and grader/. No real grader, human labeling study or protected holdout was executed.', '',
        'Only complete-separated has combined exit 0. The other five have exposure exit 1 and',
        'grader_review_required true. Native grader replay itself is not a performance pass/fail gate.',
        'An exit 0 still does not establish truth, independence, absence of contamination or approval.', '',
        'complete-separated: all references are resolved in this separate constructed control and the grader',
        'matches them. Full validation and no-declared-overlap agreement are 8/8; both assisted cases remain.',
        'No label is resolved or changed by the review tool; this demo supplies different fixed inputs.', '',
        'selective-exclusion: two assisted reference failures receive false passes. Both fingerprints also',
        'appear in the declared public history under renamed IDs. Full validation has 4/6 decided agreement',
        'and two false passes. The no-declared-overlap stratum has 6 planned items, 4/4 decided agreement',
        'and zero assisted cases. Both errors remain in known overlap; none was corrected.', '',
        'exposed-correct: the same grader errors remain, but two correctly graded validation fingerprints',
        'are in the public history. Full agreement is still 4/6; no-declared-overlap agreement is 2/4',
        'over 6 planned items, retaining both assisted false passes. Stratification need not improve scores.', '',
        'missing-history: the required public plan stays pinned but its file is absent. All 8 validation',
        'items have unknown exposure. There is no no-declared-overlap denominator to call perfect.', '',
        'unknown-family: only case-06 lacks a declared family. It and one false pass remain unknown;',
        'the no-declared-overlap stratum has 7 planned items, 4/5 decided agreement and one false pass.',
        'Do not discard the unknown item or invent a separate family to improve coverage.', '',
        'reordered-plan: the selective-exclusion current item list is reversed while the grader still sorts',
        'by item ID. The result remains 4/6 versus 4/4, with zero assisted cases in no-declared-overlap.',
        'Exposure positions must be resolved through the pinned original plan, not zipped to grader rows.', '',
        'All five adverse examples retain two unresolved validation references and their abstaining judgments.',
        'Decided-only agreement is not coverage: exclusions, missing outcomes and uncertain labels stay visible.',
        'Keep full and stratum denominators together; groups overlap and are not pooled. Do not tune family',
        'assignments or select historical inventories after seeing judgments. Pins cannot prove chronology.', '',
        'Family relations and historical use are declarations. No original evidence bytes, actual model access,',
        'training contamination, representative accuracy or independent validation are established.',
        'Real controls must be independently retained. Demo hashes are illustrative, not receiving approvals.',
        'IDs, labels and fingerprints may be sensitive. Keep originals private; nothing is sanitized or uploaded.',
        'Replay from this directory with the matching trusted harness:', '', *commands, '',
    ]
    with (directory / 'README.txt').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(guide))
    return directory
