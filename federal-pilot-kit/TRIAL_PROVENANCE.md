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

## Find a replacement across several reports

The missing-run query returns **zero rows for a replacement**. Both files
exist, but the same score can conceal a different authority failure. To
reconcile a batch, load the three verified demo `provenance.nt` files into
one empty local default graph. Use a trusted offline SPARQL 1.1 engine;
the kit doesn't ship a database. Run [trial-inventory.rq](queries/trial-inventory.rq).

Expect **nine rows**, even though the reports share one plan. Runs 01
and 03 are unchanged in all three. Identify reports by the SHA-256 of
their exact `review/report.json` bytes, not by their position in the results.

| Report | Run 02 | Before file | After file |
| --- | --- | --- | --- |
| late | arrived | unbound | A |
| replaced | revised | A | B |
| withdrawn | withdrawn | A | unbound |

A and B stand for distinct file IRIs. Compare two identical partial
inventories and a run explicitly missing from both is `absent`, even if
another report contains the file. A missing link alone is not proof of
absence. Incomplete graphs can silently drop rows.

Export the SELECT result as [SPARQL Results JSON](https://www.w3.org/TR/sparql11-results-json/)
to `results.srj`. Check it without a database or network:

```sh
python3 -I -B -S federal-pilot-kit/queries/check_inventory.py results.srj --demo
```

This regenerates the reference reports, not the query. It checks every
report, run, state and ordered file pair. Swapping A and B fails even
when all nine rows and state counts are present.

For real comparisons, first [verify each review](TRIAL_DELTA.md#compare-and-reproduce)
against its retained source pins. Separately retain the SHA-256 of each
verified `report.json`. Load only those verified graphs, rerun the query,
then supply each report and its retained digest once:

```sh
python3 -I -B -S federal-pilot-kit/queries/check_inventory.py batch.srj \
  --report first/review/report.json "$first_pin" \
  --report second/review/report.json "$second_pin"
```

Use 1–20 distinct reports (up to 2,000,000 bytes each, subject to the
kit's JSON limits). Keep the query's variable order, omit unbound keys
and use plain or `xsd:string` state literals. Export only `head.vars` and
`results.bindings` (up to 512,000 bytes); row order does not matter.
Exit **0** means matching inventory rows, **2** means rejection. Check
missing or repeated rows, graph selection and file pins before proceeding.
The check cannot prove how the result was produced, whether the store
has other data, or whether a byte change altered a decision.

## What the graph records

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
