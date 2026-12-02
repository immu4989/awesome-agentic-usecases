# Native OpenACR reference inputs

Copied byte-for-byte from [GSA/OpenACR](https://github.com/GSA/openacr/tree/86f890a07a2a193d2a9404fb57d2cc2d62a60a4f),
commit `86f890a07a2a193d2a9404fb57d2cc2d62a60a4f` (reference package 0.3.8, schema 0.1.0):

| Retained file | Upstream path | SHA-256 |
|---|---|---|
| `native-valid.yaml` | `tests/examples/valid.yaml` | `7e20646dad901b776b5621a61565d94c443159ea17bb1e0907ca63e626ec6713` |
| `native-catalog.yaml` | `catalog/2.4-edition-wcag-2.0-508-en.yaml` | `8f14baa31128d3bb0bf6fd9d8ff907b93b208824c88ff1bac5535dcc4ad09199` |

The source is an upstream synthetic example, **not** an executed exporter capture, actual
vendor assessment, human accessibility test, or independently reproduced government result.
It contains eight component declarations: three supports, two partially-supports, one
does-not-support and two not-applicable. The software chapter is disabled; hardware contains
notes only. No source catalog is declared; the reference tool permits external catalog selection.
Tests select an explicit small receiving census and retain all eight declarations unchanged.
This does not establish complete official schema validation or conformance.

The full catalog contains 339 chapter/criterion/component slots under this intake parser.
Its membership does not establish applicability to any real procurement. Do not derive a
production receiving census solely from a vendor delivery or reuse fixture plan pins as approval.

[LICENSE.md](LICENSE.md) retains the upstream licensing explanation. Government-created
portions are public domain/CC0; W3C-derived catalog content has separate terms. The applicable
[W3C notice](W3C-NOTICE.md) is included. These original YAML files are unmodified.
