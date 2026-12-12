"""Construct a three-format supplier handoff, not genuine supplier or production evidence."""

from pathlib import Path
import tempfile

from .agent_bom import digest, rendered
from .evidence_index import create_index, verify_index
from .openvex_demo import demo_inputs as openvex_inputs
from .openvex_review import payloads as openvex_payloads
from .sarif_demo import demo_inputs as sarif_inputs
from .sarif_review import payloads as sarif_payloads
from .sbom_demo import demo_inputs as sbom_inputs
from .sbom_review import payloads as sbom_payloads


VARIANTS = {'complete-with-open-findings': 0, 'missing-inventory': 1, 'substituted-source': 1}
NATIVE_EXITS = {'scan': 1, 'claims': 0, 'inventory': 1}


def demo_inputs(variant='complete-with-open-findings'):
    """Fixed test controls only; never derive real receiving authority from a delivery."""
    if variant not in VARIANTS:
        raise ValueError('supplier_index_demo_variant_invalid')
    definitions = (
        ('scan', 'sarif-review', 'Retain the declared suppressed scanner finding; no scanner was executed.',
         sarif_inputs('suppressed-failure'), sarif_payloads),
        ('claims', 'openvex-review', 'Retain an unverified under-investigation declaration.',
         openvex_inputs('complete-unknown'), openvex_payloads),
        ('inventory', 'sbom-review', 'Retain the missing explicit leaf dependency entry.',
         sbom_inputs('missing-leaf-row'), sbom_payloads),
    )
    items, files, directories = [], {}, []
    for identity, profile, purpose, (plan, source), payloads in definitions:
        plan_raw, source_raw = rendered(plan), rendered(source)
        controls = {'plan_sha256': digest(plan_raw), 'source_sha256': digest(source_raw)}
        items.append({'item_id': identity, 'profile': profile, 'purpose': purpose, 'controls': controls})
        if variant == 'missing-inventory' and identity == 'inventory':
            continue
        # A newly recomputed valid child can still deliver different original source bytes.
        # Whitespace preserves the parsed declaration and makes no new security assertion.
        delivered_raw = b' ' + source_raw if variant == 'substituted-source' and identity == 'claims' else source_raw
        report, members = payloads(plan_raw, delivered_raw, plan_sha256=controls['plan_sha256'])
        if report['exit_code'] != NATIVE_EXITS[identity] or report['security_decision'] != 'not_assessed':
            raise ValueError('supplier_index_demo_child_expectation_failed')
        files.update({identity + '/' + name: raw for name, raw in members.items()})
        directories.append(identity)
    request = {'request_version': 'aau-evidence-index-request/1.0',
               'purpose': ('Constructed supplier handoff: separately pinned SARIF, OpenVEX and SBOM sources. '
                           'No common product identity, authentic execution, verified claims or approval is asserted.'),
               'items': items, 'bindings': []}
    return request, files, directories


def create_demo(directory):
    if directory.exists() or directory.is_symlink():
        raise ValueError('supplier_index_demo_output_exists')
    directory.mkdir(parents=True, exist_ok=False)
    commands = []
    for variant, expected in VARIANTS.items():
        request, files, directories = demo_inputs(variant)
        with tempfile.TemporaryDirectory(prefix='aau-supplier-index-') as temporary:
            delivery = Path(temporary)
            for name in directories:
                (delivery / name).mkdir()
            for name, raw in files.items():
                with (delivery / name).open('xb') as stream:
                    stream.write(raw)
            request_raw = rendered(request)
            pin = digest(request_raw)
            report = create_index(request_raw, delivery, directory / variant, request_sha256=pin)
            if (report['exit_code'] != expected or report['decision_status'] != 'not_assessed'
                    or report != verify_index(directory / variant, request_sha256=pin)):
                raise ValueError('supplier_index_demo_replay_failed')
            for item in report['items']:
                if variant == 'missing-inventory' and item['item_id'] == 'inventory':
                    if item['verification_status'] != 'missing' or item['native_report'] is not None:
                        raise ValueError('supplier_index_demo_missing_slot_failed')
                elif (item['native_report'] is None
                      or item['native_report']['exit_code'] != NATIVE_EXITS[item['item_id']]):
                    raise ValueError('supplier_index_demo_native_outcome_lost')
            if variant == 'substituted-source':
                claims = next(item for item in report['items'] if item['item_id'] == 'claims')
                if claims['verification_status'] != 'receiver_controls_not_matched':
                    raise ValueError('supplier_index_demo_substitution_not_detected')
            commands.append(f'aau evidence-index verify {variant} --request-sha256 {pin}  # exit {expected}')
    lines = [
        '# Three formats, one handoff, no combined approval', '',
        'All inputs are constructed public test data. No scanner or product was executed, no supplier',
        'claim was authenticated, and no software inventory or government adoption was established.', '',
        '- complete-with-open-findings: index exit 0 means the three packets replay with their exact',
        '  plan and source pins. SARIF still has a suppressed finding (native exit 1), OpenVEX retains',
        '  an unverified under-investigation declaration (native exit 0), and SBOM still lacks an',
        '  explicit leaf dependency entry (native exit 1). No favorable result cancels another finding.',
        '- missing-inventory: the requested inventory slot remains missing. Index exit 1.',
        '- substituted-source: an OpenVEX child is correctly regenerated under the original plan',
        '  after adding whitespace to its source. It is a valid child with the same parsed declaration,',
        '  but the independently requested original-source pin does not match. Index exit 1.', '',
        'No cross-format identity bindings are requested. Co-delivery does not establish that a scan,',
        'vulnerability declaration and inventory concern the same product, version, build or scope.',
        'All native not_assessed fields remain intact. Security, remediation, inventory completeness,',
        'claim validity and standards conformance are not promoted into decisions by the index.', '',
        'The pins below illustrate mechanics using known synthetic bytes, not production authority.',
        'For real work, obtain and protect receiver-approved source, plan and request pins independently',
        'of the delivered evidence. A self-consistent supplied manifest is not authentication.', '',
        'Open the generated top-level review.html after inspecting the files. Original member bytes',
        'remain under evidence/; an index does not sanitize private data or authorize publication.', '',
        'Replay with the matching trusted harness from this directory:', '', '```sh', *commands, '```', '',
        'Exit 2 means invalid controls or failed replay. No exit code authorizes deployment.', '',
    ]
    with (directory / 'README.md').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(lines))
