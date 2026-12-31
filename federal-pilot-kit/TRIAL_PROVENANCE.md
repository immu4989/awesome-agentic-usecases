# Which trial returns are missing?

Use the [snapshot comparison](TRIAL_DELTA.md) to trace a report back to
its inputs. From a trusted checkout, generate and recheck synthetic examples:

```sh
python3 -I -B -S federal-pilot-kit/tools/trial_delta.py demo --out teaching
python3 -I -B -S federal-pilot-kit/tools/trial_delta.py verify-demo teaching
```

Import `teaching/late/review/provenance.nt` as
[RDF 1.1 N-Triples](https://www.w3.org/TR/n-triples/) into the **default
graph** of a trusted local RDF store. Run this SPARQL 1.1 query locally:

```sparql
PREFIX aau: <https://immu4989.github.io/awesome-agentic-usecases/ns/pilot/>
PREFIX prov: <http://www.w3.org/ns/prov#>
SELECT ?report ?snapshot ?run WHERE {
  ?report prov:wasGeneratedBy ?comparison .
  VALUES (?role ?snapshot) {
    (aau:beforeInventory "before")
    (aau:afterInventory  "after")
  }
  ?comparison ?role ?inventory .
  ?inventory aau:missingRun ?run .
}
```

Expect one **before** row ending in `/run-02`. In a fresh graph,
`withdrawn` gives one **after** row; `replaced` gives none. No rows means
no explicit gaps found, not that all answers matched or that a test ran.

The [PROV-O](https://www.w3.org/TR/prov-o/) comparison activity uses the
series plan and both inventories. Only present files are `prov:hadMember`
of an inventory. A missing run names a planned slot, not a fabricated file.
Report, `series/plan.json` and return identifiers end in `sha256/` plus
the digest of the exact file bytes; identical bytes share an identifier.
Inventory identifiers use each snapshot’s `returns_sha256`.

For your own snapshots, `compare` writes `review/provenance.nt` alongside
`report.json`. Like `verify-demo`, `verify` regenerates the graph and checks
its exact bytes. Keep the original file; re-exporting can change its bytes.
The identifiers are local names, not endpoints to fetch. Keep hashes and
run metadata private. The graph does not establish authorship or chronology.
