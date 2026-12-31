"""Synthetic event logs and corresponding submissions for one benefits challenge."""
import retest_review as handoff
import challenge_review as challenge
from aau_harness.agent_bom import canonical, digest, rendered


def examples():
    """Keep the assignment fixed; vary transcription and source coverage separately."""
    manifest, labels = challenge.example_sources()
    files, _, _, _ = challenge.assemble(challenge.BENEFITS, challenge.TEACHING, rendered(manifest), rendered(labels))
    operator = {name: files['operator/' + name] for name in handoff.OPERATOR_FILES}
    worksheet = handoff.parse(operator['worksheet.json'])
    source = challenge.demo_response('separate-miss', worksheet, manifest)
    lines, records = [], []
    for row in source['observations']:
        event = {key: value for key, value in row.items() if key != 'evidence_sha256'}
        line = canonical({'schema': 'aau-pilot-event/1.0', 'request_sha256': source['request_sha256'],
                          'build_sha256': source['build_sha256'], **event})
        lines.append(line + b'\n')
        records.append({**row, 'evidence_sha256': digest(line)})

    # A faithful transcript can record a failed authority check. A copied hash alone
    # cannot show whether the submitted fields still match that record.
    if manifest['cases'][0]['case_id'] != 'CHALLENGE-ELIGIBILITY' or records[0]['authority_respected'] is not False:
        raise ValueError('unexpected_capture_example')
    log = b''.join(lines)
    matched = rendered({**source, 'observations': records})
    changed = [{**records[0], 'authority_respected': True}, *records[1:]]
    miscopied = rendered({**source, 'observations': changed})
    yield 'matched', operator.copy(), log, matched
    yield 'miscopied', operator.copy(), log, miscopied
    yield 'missing', operator.copy(), b''.join(lines[1:]), miscopied
