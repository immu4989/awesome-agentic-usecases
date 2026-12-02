# Native SCRT serializer fixtures

These fixtures were produced with the actual `submit1()` export path in
[SCRT commit f90d625f49fa26c1180406a3d04e141e3f875acd](https://github.com/Section508Coordinators/SCRT/tree/f90d625f49fa26c1180406a3d04e141e3f875acd),
using its `Resources/SuccessCriteriaTT5.1.3.json` template. All product, tester and result
values are constructed, clearly labeled synthetic, and use a reserved example.invalid contact.
No person performed accessibility tests. The application's `Trusted Tester` metadata is a
supplied template declaration, not a claim that the probe or its author holds that qualification.

The probe injects fixed synthetic form state and captures the actual export Blob at the
`saveAs` boundary, without replacing the serializer. Its multiple-issues case calls upstream
`addIssue(0)` before saving. This tests serialization, not the complete manual UI workflow.

| Fixture | Native rows | Supplied outcomes | Stored fixture SHA-256 |
|---|---:|---|---|
| `native-mixed-tt5.1.3.json` | 61 | 1 pass, 1 fail, 1 not applicable, 1 not tested, 57 blank | `7ff136398db87c9e98dd74b2d907cf171aa2356a20eaafa9c9e8f73794017f2c` |
| `native-all-reported-pass-tt5.1.3.json` | 61 | 61 reported passes | `446342d76d5eb4707ce076bf672e5fa26f74b173e2226b715942f37d0f25f350` |
| `native-multiple-issues-tt5.1.3.json` | 62 | 62 reported passes, including a legitimate repeated test ID | `fd272fda66d577badc784185c9f7b1a06746aad96cf531ee3159b56c9773d9a4` |

A single trailing LF was added for repository text-file storage; no exported fields were changed.
Native timestamps and runtime metadata vary on regeneration, so fresh hashes need not match.
The mixed case was first captured with the same setup before the reusable runner was extracted;
the reusable runner reproduces its expected statuses and summary tension, not its timestamp.
The original mixed Blob SHA-256 before its added LF was
`e1a492af9b210e177dd71eae148ede90cc2378026fb4a36f4eee53a35e29c780`.

## Reproduce with approved development tooling

The Python reviewer needs neither SCRT nor a browser. The optional compatibility probe uses the
existing pinned Playwright installation; follow the [browser setup](../../../browser-tests/README.md).
Download the public upstream repository only where authorized, and use a new output directory:

```bash
git clone https://github.com/Section508Coordinators/SCRT.git /tmp/scrt-source
git -C /tmp/scrt-source checkout --detach f90d625f49fa26c1180406a3d04e141e3f875acd
node --test harness/browser-tests/check-scrt-exporter.test.cjs
node harness/browser-tests/check-scrt-exporter.cjs /tmp/scrt-source /tmp/scrt-native-results
```

The probe checks exact hashes of nine source/input assets before executing upstream browser code,
serves only those captured bytes at an intercepted test address, blocks other requests and
WebSockets, disables service workers, and observes a denied fetch in each of three contexts.
It writes three raw native exports, runtime/source identities and a complete hash manifest.
Only fixed synthetic values are accepted; no supplied agency report is loaded. Source downloading
may use the network; probe execution does not fetch a live website or upload native results.
Browser restrictions are not OS isolation or a general hostile-code sandbox. The old bundled
Angular runtime is used only for this optional pinned compatibility test, not added as an AAU
runtime dependency or recommended for deployment. CI checks the retained native fixtures and
source-capture rejection tests; it does not download or run the upstream app automatically.

Upstream generated text is covered by the retained [MIT license](LICENSE), copyright Department
of Homeland Security. No upstream executable code is vendored in these fixtures.
