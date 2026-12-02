# Retained native axe result

`native-positive-4.14.1.json` is unmodified JSON from this repository's
`harness/browser-tests/check-axe.cjs` positive-control run using axe-core 4.14.1,
Playwright 1.62.1 and Chromium 151.0.7922.34 on macOS. Recorded timestamp:
2026-12-01T05:23:34.355Z. SHA-256:
`ab9302788da744e7e1208ede465513990e6968e65d749662e3d8a82550a7f3b3`.

Fixed synthetic HTML was served in memory at the intercepted
`https://aau-reports.invalid/fixture` address; no live website or user evidence was scanned.
This actual engine output differs from the constructed manual-review walkthroughs. It checks
compatibility for these retained bytes, not every axe option/version or real-world accessibility.
No manual testing or conformance claim is attached.

`native-button-name-4.14.1.json` retains the same runner's unnamed-button negative control
at 2026-12-01T05:23:34.455Z, with SHA-256
`93283a3633db7c096fe1914402eb5b3b54634ed8c28c8e816064568f70ab9587`.
Its actual violation must survive import even though the receiving plan requests another rule.

For fresh captures follow the [browser-test guide](../../../browser-tests/README.md).
Timestamps/browser metadata will differ; fresh hashes need not match. The engine package is
pinned by exact version and integrity in that directory's lockfile. Axe-core is MPL-2.0
licensed; generated output includes rule descriptions. See the
[upstream license](https://github.com/dequelabs/axe-core/blob/v4.14.1/LICENSE), retained in [LICENSE](LICENSE).
No engine code is vendored here; Python tests require no engine or browser.
