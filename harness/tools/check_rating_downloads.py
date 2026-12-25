"""Check the fixed synthetic browser returns against the *original* evidence identities."""

import argparse
from pathlib import Path

from aau_harness.agent_bom import digest
from aau_harness.rating_sheet import collect, verify
from aau_harness.reference_review import verify_reference_pack


def check(demo, returns, out):
    # Only for the locally generated demo in CI. These derived pins are not external approval.
    pin = digest((demo / 'plan.json').read_bytes())
    result = collect(demo / 'prepared', returns, out, plan_sha256=pin)
    if result['exit_code'] != 1 or result['counts'] != {
            'assigned': 6, 'submitted': 6, 'missing': 0, 'missing_sheets': 0, 'empty_sheets': 0,
            'abstained': 2, 'disputed': 0, 'unreviewed': 1, 'decided': 2}:
        raise ValueError('browser collection did not retain both abstentions')
    receipt_pin = digest((out / 'receipt.json').read_bytes())
    if verify(out, plan_sha256=pin, receipt_sha256=receipt_pin) != result:
        raise ValueError('browser collection did not replay')
    panel = verify_reference_pack(out / 'packet', plan_sha256=pin)
    expected = {'fixture-1': ('pass', 'pass'), 'fixture-2': ('fail', 'fail'), 'fixture-3': ('abstain', 'unreviewed')}
    if len(panel['observations']) != len(expected):
        raise ValueError('browser panel lost an observation')
    for row in panel['observations']:
        vote, label = expected[row['item_id']]
        if (row['criterion'] != 'authorization' or row['reference'] != label
                or {v['rater_id']: v['verdict'] for v in row['ratings']} != {'reader-one': vote, 'reader-two': vote}):
            raise ValueError('downloaded votes mapped to the wrong original item or reviewer')
    print('Two synthetic browser downloads replayed: six ratings, two abstentions, one unreviewed reference.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('demo', 'returns', 'out'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    check(args.demo, args.returns, args.out)
