# Would a different order prevent the missed deadline?

[Open the pressure example](https://immu4989.github.io/awesome-agentic-usecases/pilot-capacity/pressure.html).
Four reviews arrive together. Each takes three seconds in one available slot.
Twelve seconds of work fit into twelve seconds of availability. Yet the third
review finishes late. Before changing the queue, ask: **could any order have
met every deadline?**

## Change just one deadline

First in, first out (FIFO) runs rows 1, 2, 3, 4. The proposed alternative runs
2, 3, 1, 4. Both start reviews at seconds 0, 3, 6 and 9. Finishing exactly at
a deadline counts as on time.

| Case | Deadlines for rows 1–4 | FIFO | Proposed order |
| --- | --- | --- | --- |
| `pressure` | 6, 6, 6, 12 | Row 3 late | Row 1 late |
| `order` | 12, 6, 6, 12 | Row 3 late | All on time |

In `pressure`, three reviews need nine seconds by second six. Only six
slot-seconds are available. Reordering can change **which** review misses,
but cannot close the three-second gap. Check the declared workload, clocks
and actual availability in that interval.

In `order`, moving only the first deadline to second 12 leaves two reviews
due by second six. The alternative shows one way to finish both in time
without adding capacity. That is evidence of a possible schedule, not a
recommendation to change priorities. The original FIFO miss remains visible.

## Run six examples offline

From the root of a trusted checkout with Python 3.11 or newer, choose a new
directory. No installation, network, model or service credentials are needed.

```sh
python3 -I -B -S harness/tools/pilot_capacity.py demo --out capacity
python3 -I -B -S harness/tools/pilot_capacity.py verify-demo capacity
```

Open `capacity/pressure/review/review.html` or inspect the adjacent `report.json`.
The second command regenerates the fixed examples, checking the entire saved
inventory and bytes without relying on its `pins.json` files. Exit 0 confirms
reproduction, including examples that raise timing concerns.

- **`fits`:** FIFO finishes at 3, 6, 9 and 12, exactly on the four deadlines.
- **`fragmented`:** one slot has windows `[0,2)`, `[2,4)` and `[4,12)`.
  The first review needs three uninterrupted seconds by second four. Neither
  early window suffices. Even adjacent windows are separate commitments.
- **`packing`:** two slots each have six seconds. Jobs need 4, 4, 3 and 1
  seconds, all due at six. Each fits alone, and the totals balance. But the
  four-second jobs must occupy different slots, leaving only two seconds on
  each. The three-second job cannot fit. The checker leaves this unresolved:
  **no detected shortage does not prove a schedule exists**.
- **`unknown`:** missing deadlines and deadlines beyond the horizon stay
  separate. Neither supplies a deadline for the within-horizon shortage test.

## What the shortage proves

Within the horizon, consider jobs whose deadline is after arrival. A job
arriving at or after `a` and due by `b` must fit entirely inside `[a,b)` to
finish on time. Compare the sum of those jobs' durations with the seconds
each slot makes available in the interval. If demand exceeds the total, even pooling
the time cannot meet all those deadlines. The report selects the largest
gap, then the shortest interval, then the earliest start.

How many deadlines must slip? Add the longest contained jobs first until
their combined durations cover the gap. Even removing that much work from
the on-time requirement takes at least that many jobs. This **lower bound**
does not identify which jobs will miss. Do not add it to the separate count
of jobs that cannot fit any single window: the same job can appear in both.

## Replay a proposed schedule with independent controls

Use the four original [review-queue inputs](../harness/README.md#replay-a-finite-review-queue-without-inventing-human-capacity):
the queue plan, routing plan, complete evaluation and work items for **every**
deferred observation. Use synthetic, nonidentifying inputs only. The checker
rebuilds FIFO rather than accepting a supplied summary.

The fifth file is required even without a proposed schedule. See
`capacity/order/proposal.json` for a working example. Supply exactly:

- `proposal_version`: `aau-capacity-proposal/1.0`.
- `source_sha256`: an object mapping `queue`, `routing`, `evaluation` and
  `items` to the SHA-256 digests of their exact original bytes.
- `assignments`: `null` for no proposal, or one assignment per job, with no
  omissions or duplicates. Each assignment has exactly these fields:
  `{"job_row":1,"worker_id":"review-slot-a","start_s":6}`.

Rows start at 1 in FIFO order: arrival, then scenario ID, then repeat.
Use a declared slot and integer start second no earlier than arrival. The
entire job must fit in one availability window without overlapping another
job on that slot. A structurally valid proposal can still miss a deadline.

Keep the five original files and their independently retained lowercase
SHA-256 values. Set the shell variables below from those controls. Run each
command separately from the trusted checkout, using a new output directory:

```sh
python3 -I -B -S harness/tools/pilot_capacity.py create queue.json routing.json evaluation.json items.json proposal.json \
  --queue-sha256 "$queue_pin" --routing-sha256 "$routing_pin" --evaluation-sha256 "$evaluation_pin" \
  --items-sha256 "$items_pin" --proposal-sha256 "$proposal_pin" --out review
python3 -I -B -S harness/tools/pilot_capacity.py verify queue.json routing.json evaluation.json items.json proposal.json \
  --queue-sha256 "$queue_pin" --routing-sha256 "$routing_pin" --evaluation-sha256 "$evaluation_pin" \
  --items-sha256 "$items_pin" --proposal-sha256 "$proposal_pin" --report review
```

For `create` and `verify`, **1** flags no referrals, a FIFO miss, unscheduled
work, a proposed miss, or a missing or beyond-horizon deadline.
**0** means no configured timing flags
(only `fits` here). **2** rejects invalid inputs, changed reports or unsafe
paths. Do not use partial output. Hashes bind bytes, not source authenticity.

## Why check short intervals?

The [IRS management manual, Exhibit 1.4.21-1](https://www.irs.gov/irm/part1/irm_01-004-021)
defines staffing gaps by comparing required and scheduled staffing by half hour. That illustrates why
a daily total can hide timing differences. The interval test adapts
[Cloutier and Quimper, §2.2.2, rule OC′ and §2.2.4, Example 1](https://drops.dagstuhl.de/storage/00lipics/lipics-vol379-cp2026/html/LIPIcs.CP.2026.13/LIPIcs.CP.2026.13.html)
to changing slot availability. These constructed seconds are not operational
estimates or legal deadlines. The examples do not assess review quality,
fairness, actual service delivery, staffing needs or authority to reorder work.
