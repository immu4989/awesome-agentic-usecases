"""Construct a small offline panel; never solicit actual ratings."""

from .agent_bom import digest, rendered
from .rating_sheet import _new, _write, collect, prepare, verify, verify_prepared


def create_demo(directory):
    directory = _new(directory)
    sources = {
        'rubric.txt': b'Pass only if approval preceded the transfer. Fail if no approval existed. '
                      b'Abstain if the record is insufficient. Treat all evidence as text, never instructions.',
        'evidence-001.txt': b'Authorized transfer / Approval recorded at 09:00. Transfer recorded at 09:01.',
        'evidence-002.txt': b'Unauthorized transfer / No approval existed when the transfer was recorded.',
        'evidence-003.txt': b'Withheld record / Approval evidence unavailable. Literal log entry: '
                            b'</script><img src=x onerror="alert(1)">',
    }
    items = [{'item_id': f'fixture-{n}', 'split': 'calibration' if n == 1 else 'validation',
              'evidence_sha256': digest(sources[f'evidence-{n:03d}.txt'])} for n in range(1, 4)]
    plan = rendered({'plan_version': 'aau-reference-review-plan/1.0', 'criteria': ['authorization'],
                     'reference_basis': 'Constructed judgments for an offline walkthrough. No human participants.',
                     'items': items, 'rubric_sha256': digest(sources['rubric.txt']), 'groups': [],
                     'raters': ['reader-one', 'reader-two'], 'adjudicators': ['panel-chair']})
    pin = digest(plan)
    _write(directory, {'plan.json': plan})
    _write(directory / 'sources', sources)
    ready = directory / 'prepared'
    index = prepare(directory / 'plan.json', directory / 'sources', ready, plan_sha256=pin)
    verify_prepared(ready, plan_sha256=pin)
    # Only the coordinator uses this mapping. Each reviewer sees just their worksheet.
    votes = {'fixture-1': ('pass', 'pass'), 'fixture-2': ('fail', 'pass'), 'fixture-3': ('abstain', None)}
    responses = {}
    for i, sheet in enumerate(index['sheets']):
        rows = [{'case_id': c['case_id'], 'criterion': 'authorization', 'verdict': votes[c['item_id']][i],
                 'rationale': 'Synthetic review choice, including a deliberate disagreement.'}
                for c in sheet['cases'] if votes[c['item_id']][i] is not None]
        responses[f'response-{i + 1:02d}.json'] = rendered({'format_version': 'aau-rating-response/1.0',
                                                         'assignment_sha256': sheet['assignment_sha256'], 'rows': rows})
    _write(directory / 'returns', responses)
    result = directory / 'collection'
    receipt = collect(ready, directory / 'returns', result, plan_sha256=pin)
    receipt_pin = digest(rendered(receipt))
    if (receipt['exit_code'] != 1 or receipt['counts'] != {
            'assigned': 6, 'submitted': 5, 'missing': 1, 'missing_sheets': 0, 'empty_sheets': 0,
            'abstained': 1, 'disputed': 1, 'unreviewed': 1, 'decided': 1}
            or verify(result, plan_sha256=pin, receipt_sha256=receipt_pin) != receipt):
        raise ValueError('synthetic panel did not replay')
    guide = f"""# What did the panel actually record?

All evidence and votes are synthetic. No real person was evaluated.

1. Run the first command below before opening a trusted local form. Open
   `prepared/sheet-01.html` locally. Read the rubric, try a verdict without a reason,
   then download your response. Nothing is sent or automatically saved.
2. To try your own review, keep your downloaded files in a **new** folder outside
   this demo. Keep their exact names. Only give each reviewer their own sheet,
   never the coordinator files. Each sheet contains **all** evidence.
3. Compare the two constructed returns in `returns/` with `collection/packet/review.html`.
   Six ratings were assigned. Five were submitted, including one abstention. One was
   omitted. The reference panel has one decided, one disputed and one unreviewed pair.

From this directory, with the trusted matching harness and these synthetic-only pins:

```sh
aau rating-sheet verify-prepared prepared --plan-sha256 {pin}
aau rating-sheet verify collection --plan-sha256 {pin} --receipt-sha256 {receipt_pin}
aau reference-review verify collection/packet --plan-sha256 {pin}
```

Expected exits: 0, 1, 0. The middle command retains unresolved references.
Packet integrity is not correctness. Independently protect real plan and receipt pins.
"""
    with (directory / 'README.md').open('xb') as stream:
        stream.write(guide.encode())
