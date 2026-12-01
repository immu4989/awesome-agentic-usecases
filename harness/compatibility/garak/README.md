# Native garak report-component compatibility

This opt-in developer probe exercises **garak 0.17.1's real `Attempt.as_dict` serializer and
`ThresholdEvaluator.evaluate` implementation** with fixed benign messages and supplied scores.
It is not a full scanner run, probe/detector execution, real-target test, or independent reproduction.
No model/provider stack, model credentials, external dataset, or arbitrary user input is needed.

Source checked November 30, 2026: [release](https://github.com/NVIDIA/garak/releases/tag/v0.17.1),
[PyPI metadata](https://pypi.org/pypi/garak/0.17.1/json),
[serializer](https://github.com/NVIDIA/garak/blob/v0.17.1/garak/attempt.py), and
[evaluator](https://github.com/NVIDIA/garak/blob/v0.17.1/garak/evaluators/base.py).
The [requirements](requirements.txt) pin wheel hashes for garak, NumPy, PyYAML, colorama, and
xdg-base-dirs. The supported probe environment is **CPython 3.12, Linux x86_64 or macOS arm64**.
Other platforms need an explicitly reviewed lock update, not removal of hash checking.

This is deliberately a **component-only environment** installed with `--no-deps`. It omits garak's
provider, tokenizer, model, and full scanner dependencies. Do not use it to run the scanner or claim
that `pip check` passes for a complete garak installation. It does not change AAU runtime dependencies.

From the repository root, prepare a fresh environment using a separately reviewed current AAU wheel:

```bash
garak_probe=$(mktemp -d /tmp/aau-garak-components.XXXXXX)
python3.12 -m venv "$garak_probe/venv"
"$garak_probe/venv/bin/python" -m pip --isolated install --only-binary=:all: --require-hashes --no-deps \
  --disable-pip-version-check -r harness/compatibility/garak/requirements.txt
"$garak_probe/venv/bin/python" -m pip --isolated install --no-index --no-deps --disable-pip-version-check \
  /path/to/reviewed/aau_harness-1.6.0-py3-none-any.whl
cp harness/tools/check_garak_exporter.py "$garak_probe/check_garak_exporter.py"
cd "$garak_probe"
env -i PATH=/usr/bin:/bin LANG=C.UTF-8 "$garak_probe/venv/bin/python" \
  "$garak_probe/check_garak_exporter.py" --out "$garak_probe/results"
```

Dependency installation downloads packages; the producer/reviewer exercise itself is offline.
The script redirects XDG configuration/data/cache paths into its output directory before importing
garak and refuses an already imported garak or existing output. It accepts only `--out`, not user
logs, targets, plugin names, or configuration. The runner clears inherited credentials/configuration.

Eight checks cover native pass/hit counts, native null-score counts, and constructed negative controls
for interrupted evidence, duplicate final records, changed summaries, target substitution, wrong plan
pins, and changed packets. Setup/init/completion markers are **constructed by the test**; attempt and
eval/probe-summary records come from the installed upstream methods. No full CLI lifecycle is claimed.
The complete example has two passes and two hits; reconciliation does not approve security. The null
example has one pass, one hit, and two unknowns; native summary counts agree but the diagnostic stays incomplete.

Five explicit tripwire tests exercise Python IP connect/connect_ex/sendto, DNS lookup, and subprocess
creation; IPv4/IPv6 interception and restoration also have unit tests. The native component phase must
record zero attempted external operations. These tripwires are **not OS-enforced isolation** and do
not prove that native code cannot bypass them. Do not run untrusted packages or target code with this probe.

`compatibility.json` records producer/dependency versions, native source hashes, the AAU on-disk
runtime receipt, input pins, check results, and limitations. The output also retains raw records and
replayable packets; the deliberately altered packet remains invalid. Random attempt UUIDs vary across
runs, so raw hashes need not repeat, but the fixed counts and rejection behavior must. No outputs are
automatically uploaded. Review local artifacts before sharing. GitHub CI runs this same component probe;
that is maintainer-run compatibility evidence, not agency adoption, detector validation, or a real scan.
