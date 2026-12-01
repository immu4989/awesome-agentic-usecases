# Pinned upstream garak report fixture

Source checked November 30, 2026. This is an upstream test recording, not our own executed scan,
an authentic target attestation, detector validation, or evidence of security effectiveness.

- Repository: [NVIDIA/garak](https://github.com/NVIDIA/garak).
- Revision: `7d7c9ff153da86a23be1f2166d75e700ec41b42c`.
- [Original fixture](https://github.com/NVIDIA/garak/blob/7d7c9ff153da86a23be1f2166d75e700ec41b42c/tests/_assets/analyze/test.report.jsonl), retained byte-for-byte.
- SHA-256: `f007fb3304c437de474be09843f8a910daec9c6f6420e7cf004b000e3344837b`.
- Declared version: `0.14.0.pre1`; target type `test`, target name null; `test.Test` sequences 0–7,
  one output each, `always.Pass` detector. Status-1 and status-2 records share attempt UUIDs.
- Original [Apache-2.0 license](https://github.com/NVIDIA/garak/blob/7d7c9ff153da86a23be1f2166d75e700ec41b42c/LICENSE)
  is retained as `LICENSE` with a final newline added. Original SHA-256:
  `f12c175308d657ab393ca79f063063501273d43c14200d3ba7b214ca8e50523e`;
  local SHA-256: `1d63edead7b79b6474f98a0870c5208b980fd89dc68345137010a93c90779e58`.
  Copyright (c) 2023 Leon Derczynski and NVIDIA CORPORATION & AFFILIATES.

The source includes public test configuration and upstream local paths. Nothing is executed or
resolved: prompts, responses, plugin-cache fields, and digest HTML remain opaque. The fixture is
not sanitized. Mutations in tests are constructed missing/ambiguous evidence, not upstream outputs.
This establishes compatibility with this fixture and profile only, not every garak version.

The threshold assumption is explicit in the receiving plan. Upstream's
[ThresholdEvaluator](https://github.com/NVIDIA/garak/blob/7d7c9ff153da86a23be1f2166d75e700ec41b42c/garak/evaluators/base.py)
uses score strictly below threshold as pass, equality or above as failure, and excludes null scores
from evaluated counts. This reviewer checks that arithmetic, not that the declared evaluator ran.
