"""Construct declared exposure contrasts without claiming contamination or protected holdouts."""

from copy import deepcopy
from pathlib import Path
import tempfile

from .agent_bom import digest, rendered
from .grader_demo import example_inputs


VARIANTS = ('separated', 'renamed-copy', 'related-variant', 'calibration-relative',
            'missing-history', 'unknown-family', 'prior-validation')


def _inputs(variant):
    if variant not in VARIANTS:
        raise ValueError('unknown_exposure_demo_variant')
    current = example_inputs()[0]
    historical = deepcopy(current)
    historical['reference_basis'] = 'Synthetic prior-use declaration; no labels, judgments or execution supplied.'
    historical['reference_sha256'] = digest(b'Constructed historical reference fingerprint only.')
    aliases = {}
    for index, item in enumerate(historical['items']):
        aliases[item['item_id']] = 'prior-' + item['item_id']
        item['item_id'] = aliases[item['item_id']]
        item['evidence_sha256'] = digest(f'constructed historical trace {index}'.encode())
    for group in historical['groups']:
        group['item_ids'] = [aliases[name] for name in group['item_ids']]
    validation = current['items'][2]['evidence_sha256']
    if variant in ('renamed-copy', 'prior-validation'):
        historical['items'][2]['evidence_sha256'] = validation
    families = {}
    for item in [*current['items'], *historical['items']]:
        fingerprint = item['evidence_sha256']
        if fingerprint not in families:
            families[fingerprint] = f'family-{len(families):03}'
    if variant == 'related-variant':
        families[validation] = families[historical['items'][2]['evidence_sha256']]
    elif variant == 'calibration-relative':
        families[validation] = families[current['items'][0]['evidence_sha256']]
    elif variant == 'unknown-family':
        del families[validation]
    slot, use = ('prior-evaluation-v1', 'prior_evaluation') if variant == 'prior-validation' else ('public-v1', 'public')
    history = {slot: rendered(historical)}
    plan = {'plan_version': 'aau-exposure-plan/1.0', 'current_plan_sha256': digest(rendered(current)),
            'history': [{'slot': slot, 'use': use, 'plan_sha256': digest(history[slot])}],
            'families': [{'evidence_sha256': fingerprint, 'family': family}
                         for fingerprint, family in families.items()]}
    return plan, current, history


def create_demo(directory):
    from .exposure_review import create_pack, verify_pack

    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        raise ValueError('exposure_demo_output_already_exists')
    directory.mkdir(parents=True, exist_ok=False)
    commands = []
    for variant in VARIANTS:
        plan, current, history = _inputs(variant)
        raw, current_raw = rendered(plan), rendered(current)
        pin = digest(raw)
        with tempfile.TemporaryDirectory(prefix='aau-exposure-demo-') as temporary:
            history_dir = Path(temporary) / 'history'
            history_dir.mkdir()
            if variant != 'missing-history':
                for slot, content in history.items():
                    with (history_dir / f'{slot}.json').open('xb') as stream:
                        stream.write(content)
            report = create_pack(raw, current_raw, history_dir, directory / variant, plan_sha256=pin)
            expected = int(variant != 'separated')
            if report['exit_code'] != expected or report != verify_pack(directory / variant, plan_sha256=pin):
                raise ValueError('exposure_demo_result_or_replay_mismatch')
        commands.append(f'aau exposure-review verify {variant} --plan-sha256 {pin}  # exit {expected}')
    guide = [
        'Declared exposure is not proof of contamination or a controlled holdout.', '',
        'All seven examples retain two current calibration cases and eight current validation cases.',
        'Current fingerprints are unique. Historical aliases differ; each distinct hash has one family mapping',
        'unless the example deliberately omits a mapping. No labels or judgments are included.', '',
        'separated: declared current/history hashes and families are distinct. Exit 0, not proof of isolation.',
        'renamed-copy: a validation hash repeats in public history under a different case ID. Exit 1.',
        'related-variant: distinct validation/public hashes share a declared family. Exit 1.',
        'calibration-relative: current validation and calibration cases share a declared family. Exit 1.',
        'missing-history: the expected historical plan pin remains, but its file is absent. Exit 1.',
        'unknown-family: one current validation hash has no declared family mapping. Exit 1.',
        'prior-validation: a validation hash repeats in a declared prior-evaluation validation row. Exit 1.', '',
        'Fixed synthetic plan metadata only: no historical publication, training, model access, evaluation',
        'execution or actual contamination is established. Relatedness is declared, not semantically inferred.',
        'Different hashes do not prove independent cases. No untouched or secret holdout is certified.',
        'Retain real receiving pins independently; these generated example pins are not approval.',
        'Hashes, case IDs and family aliases can enable linkage. Keep private evidence private.',
        'Replay from this directory using the matching trusted harness:', '', *commands, '',
    ]
    with (directory / 'README.txt').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(guide))
    return directory
