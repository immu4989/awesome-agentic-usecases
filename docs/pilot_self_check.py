"""Build separate local-only feedback pages for the fixed teaching form."""
from base64 import b64encode
from hashlib import sha256
import json


TEMPLATES = 'docs/templates/'
SELF_INPUTS = ('docs/pilot_self_check.py', *(TEMPLATES + name for name in (
    'pilot-self-check.html.in', 'pilot-self-score.js', 'pilot-self-view.js',
    'pilot-compare.html.in', 'pilot-compare-score.js', 'pilot-compare-view.js')))


def feedback_pages(cases_bytes, verified_control, root, read):
    """Use only the builder's verified public fixture, never received responses."""
    source = json.loads(cases_bytes)
    control = json.loads(verified_control)
    form = sha256(cases_bytes).hexdigest()
    cases = source['cases']
    ids = [case['case_id'] for case in cases]
    pairs = control['pairs']
    members = [p[role] for p in pairs for role in ('control', 'contrast')]
    if (form != control['sha256']['participant/cases.json'] or source['synthetic'] is not True
            or len(set(ids)) != len(ids) or len(ids) != 20 or sorted(ids) != sorted(members)
            or set(ids) != set(control['key'])):
        raise ValueError('public_form_reference_mismatch')
    model = {'form_sha256': form, 'ids': ids, 'key': control['key'], 'pairs': pairs, 'cases': cases}
    data = json.dumps(model, ensure_ascii=True, separators=(',', ':')).replace('<', r'\u003c')
    sources = {name.removeprefix(TEMPLATES): read(root / name).decode('utf-8') for name in SELF_INPUTS[1:]}
    shared = (sources['pilot-self-score.js'], 'const teaching = ' + data + ';')
    return {
        'self-check.html': _page(sources['pilot-self-check.html.in'], *shared, sources['pilot-self-view.js']),
        'compare.html': _page(sources['pilot-compare.html.in'], *shared,
                              sources['pilot-compare-score.js'], sources['pilot-compare-view.js']),
    }


def _page(template, *pieces):
    script = '\n'.join(pieces).replace('\r\n', '\n')
    if ('</script' in script.lower() or template.count('{{SCRIPT}}') != 1
            or template.count('{{HASH}}') != 1):
        raise ValueError('invalid_feedback_template')
    pin = b64encode(sha256(script.encode()).digest()).decode()
    return template.replace('{{HASH}}', pin).replace('{{SCRIPT}}', script).encode()
