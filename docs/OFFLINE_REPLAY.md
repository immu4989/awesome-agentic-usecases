# Replay the pilot field guide and workbook offline

[Get the three replay files](https://immu4989.github.io/awesome-agentic-usecases/pilot-replay/).
Use this route to prepare a review on a trusted system with **Python 3.11 or
newer** but no Git checkout, package installer or network access during replay.
All examples are synthetic. No service credentials or applicant records are needed.

## 1. Check the source separately

Keep all three original ZIPs in a new private folder under your control.
There must be no existing `pilot-replay/` or `meeting/`. Never merge source
with an earlier copy: the approved digest does not cover leftover files. Use your
organization's approved transfer and software review process. Prevent automatic
extraction and keep the filenames unchanged.

| File | How to handle it |
| --- | --- |
| `pilot-replay.zip` | Python source. Verify and approve before extracting. |
| `pilot-field-guide.zip` | Evidence. Leave unopened. |
| `evaluator-start.zip` | Evidence. Leave unopened. |

Obtain the expected SHA-256 for the **approved source ZIP** through a separate
trusted channel. Compare it with the source file using an approved local tool.
Stop if you cannot confirm the source or the values differ. The download page,
`build.json` and `SHA256SUMS` help locate the revision and detect transfer
errors; a sender who replaces the file can also replace its checksum.
The Git commit ID is not the ZIP digest.

**For the person approving the transfer:** in a separately trusted, reviewed
checkout at the exact revision (original LF bytes), replace `COMMIT` below
with its full 40-character ID. This prints the expected source ZIP checksum
without using the website, a received file or the two evidence archives:

```sh
python3 -I -B -S docs/build_pilot_replay.py --source-digest COMMIT
```

Communicate that value to the receiving team through its trusted channel.
Only this preparation step uses Git; the receiving team does not need it.

After approval and a match, extract **only** `pilot-replay.zip` locally so
`pilot-replay/` sits beside the three downloads. Keep the source bytes unchanged.
Never run code directly from an archive or extract either evidence ZIP.

## 2. Rebuild both kits in one run

Open a terminal in the folder **containing** `pilot-replay/` and the three ZIPs.
Use real paths without links, junctions or `..`. Keep the directory idle during
the check. The output `meeting/` must not exist, even as an empty folder.

```sh
python3 -I -B -S pilot-replay/harness/tools/replay_pilot_pair.py receive --guide pilot-field-guide.zip --workbook evaluator-start.zip --out meeting
```

The tool regenerates both archives from the trusted source and compares the
complete bytes with the two downloads. Only if both match does it write the
locally generated files, check the result and write `meeting/receipt.json` last.

**Use only a successful run (exit 0).** A rejection (exit 2) or interruption
means stop. The tool attempts to roll back failed writes, but the folder can be
visible before completion. Never use partial output. Check the source revision,
archive bytes and paths before retrying with a fresh destination.

## 3. Recheck the handoff

Transfer the entire `meeting/` folder, preserving empty directories. Keep
annotations and exported printouts outside it. Use the same independently
approved source beside `meeting/` on the receiving system. From their parent:

```sh
python3 -I -B -S pilot-replay/harness/tools/replay_pilot_pair.py verify-folder meeting
```

This checks the complete folder and receipt against a fresh local rebuild.
Extra files, missing directories or changed bytes cause rejection. This step
does not require the original downloads and does not recheck their contents.

After success, open the local pages in a browser:

- `meeting/guide/START_HERE.html` — choose a pilot question.
  For example, can the same number of submissions hide more retries?
- `meeting/workbook/index.html` — inspect the workbook lessons.
  Check whether an apparent improvement survives a change in workload.

The receipt records each archive's digest, byte count and example results.
A reproduced finding can still be unfavorable. Successful replay does not
authenticate the publisher, establish real-world performance or approve a pilot.
