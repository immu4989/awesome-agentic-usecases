"""Build a separate local-only feedback page for the fixed teaching form."""
from base64 import b64encode
from hashlib import sha256
import json


SELF_INPUTS = ('docs/pilot_self_check.py', 'docs/templates/pilot-self-check.html.in',
               'docs/templates/pilot-self-score.js', 'docs/templates/pilot-self-view.js')


def self_check(cases_bytes, verified_control, root, read):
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
    sources = [read(root / name).decode('utf-8') for name in SELF_INPUTS[1:]]
    template, score, view = sources
    script = '\n'.join((score, 'const teaching = ' + data + ';', view)).replace('\r\n', '\n')
    if ('</script' in script.lower() or template.count('{{SCRIPT}}') != 1
            or template.count('{{HASH}}') != 1):
        raise ValueError('invalid_feedback_template')
    pin = b64encode(sha256(script.encode()).digest()).decode()
    return template.replace('{{HASH}}', pin).replace('{{SCRIPT}}', script).encode()
