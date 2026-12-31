# What evidence would change your pilot decision?

[Open the pilot field guide](https://immu4989.github.io/awesome-agentic-usecases/pilot-guide/).
Choose one question for the meeting. Before reading the examples, write down
the action you are considering and one result that would change your mind.
All 30 examples are synthetic. No account, uploads or real case records are needed.

## Choose a question

- **[Can we rely on the headline result?](PILOT_BRIEF.md)** In *Same count, different workloads*,
  four successes among five missing outcomes could put the candidate ahead
  or behind at the same workload mix. Ask **which** requests were fulfilled.
  A possible outcome is not a recovered record.
- **[Did one service get easier work?](PILOT_STRATA.md)** In *The lead reverses*, a
  33-point lead becomes a 7.5-point deficit when both services get equal
  shares of routine and complex work. Check the expected workload before
  expanding the pilot. The comparison cannot explain why assignments differed.
- **[Did requests stay fulfilled?](PILOT_TIME.md)** Compare a reopened request
  with one that stayed fulfilled. The deadline score is unchanged, but the
  candidate goes from 1.5 fewer to 5 more days unfulfilled on average.
  Ask for reopening histories before claiming faster service. Recorded time
  does not measure a person's effort.
- **[Which price is lower when demand peaks?](PILOT_PRICING.md)** The same
  300,000 cases cost $600 less than flat pricing with even demand and $400
  more with a surge. Check monthly counts and whether unused allowances
  expire. This compares one invented charge, not total savings.
- **[Could a different review order prevent a miss?](PILOT_CAPACITY.md)**
  Both queues miss the third deadline. In *Too little time*, nine seconds of work
  must fit into six; in *Different order*, the alternative meets every deadline.
  Check the deadlines and available slots before requesting more capacity.
  A possible schedule is not permission to change priorities.
- **[Did more cases need a retry?](PILOT_ACCESS.md)** Four cases finish in
  six attempts, with seven contacts and 380 seconds of active effort. In the
  first example, one case takes three attempts; in the second, two cases
  take two attempts each. First-try completions fall from three to two.
  Check the attempt history: a phone handoff need not mean a new attempt.

## Run a paper exercise

Print `meeting/worksheet.html` and the two capacity reports for anyone without
a laptop. Ask each reviewer to circle the first missed deadline, then mark
the work due by second six. Which queue has too little time regardless of
order? Agree on one piece of evidence to request, who will check it and
what finding would change the next step. Leave unknowns open.

For an access review, compare `meeting/reports/access/matched.html` with
`meeting/reports/access/retry-shift.html`. Circle each case with a failed
first attempt, counting that case only once. Then open `assisted-handoff.html`
in the same folder. Does changing channels alone tell you who had to retry?
Use `not-started.html` to distinguish a recorded stop during learning from
a missing journey. Neither belongs in the first-try success count.

## Prepare and check an offline copy

**No Git checkout?** [Take the source kit and both evidence archives](OFFLINE_REPLAY.md)
to rebuild the field guide and workbook in one run using approved Python 3.11+.

From a trusted matching checkout with Python 3.11+, use new output directories.
Build the fixed examples locally, or skip the first command and substitute the
path to the downloaded ZIP in the other two. No package installation is needed.

```sh
python3 -I -B -S harness/tools/pilot_field_guide.py build --out site
python3 -I -B -S harness/tools/pilot_field_guide.py verify site/pilot-field-guide.zip
python3 -I -B -S harness/tools/pilot_field_guide.py receive site/pilot-field-guide.zip --out meeting
```

The local build includes all the reports linked from `site/index.html`. It does
not need a running web server or an existing copy of the public site.
`verify` compares the archive with a fresh build. `receive` checks it again
and writes regenerated files, not extracted content. On a mismatch, stop and
check the revision and transfer. A checksum supplied by the same peer as the
ZIP does not authenticate the sender. Establish trust in the checkout separately.

Open `meeting/START_HERE.html` in a browser. Keep the original evidence
unchanged and save notes or printouts **outside** `meeting/`. To check the
entire folder again after transfer, including the worksheet and all six
collections, run the following. Extra files are rejected.

```sh
python3 -I -B -S harness/tools/pilot_field_guide.py verify-folder meeting
```

To recheck just one collection's evidence, run its command from the checkout:

```sh
python3 -I -B -S harness/tools/pilot_brief.py verify-demo meeting/evidence/brief
python3 -I -B -S harness/tools/pilot_strata.py verify-demo meeting/evidence/strata
python3 -I -B -S harness/tools/pilot_time.py verify-demo meeting/evidence/time
python3 -I -B -S harness/tools/pilot_pricing.py verify-demo meeting/evidence/pricing
python3 -I -B -S harness/tools/pilot_capacity.py verify-demo meeting/evidence/capacity
python3 -I -B -S harness/tools/pilot_access.py verify-demo meeting/evidence/access
```

`verify-demo` checks only that collection, not the worksheet or other pages.
A successful replay reproduces flagged results too. It does not establish
field performance or approve a pilot.

The questions follow [GAO's guidance on defining evaluation scope (chapter 2, p. 14)](https://www.gao.gov/assets/gao-12-208g.pdf#page=18).
The direct, descriptive links reflect the [U.S. Web Design System's link guidance](https://designsystem.digital.gov/components/link/).
These are design references, not endorsements.
