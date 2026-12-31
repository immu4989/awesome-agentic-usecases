# Receive the offline pilot exercise starter

This source starter supports synthetic evidence-assessment practice. After an
approved transfer, it needs an already installed, trusted **Python 3.11 or newer**;
no Git, pip, package installation, executable archive (`pyz`), model, account or
network service is required. It is not an agency-approved product or a personnel test.

## Establish trust before opening the archive

Follow your organization's software, removable-media and data-handling policies.
This guide does not authorize transfer, extraction or code execution on a restricted
workstation. Obtain `pilot-starter.zip` and its expected SHA-256 through your approved
process. Retain the expected 64-character lowercase digest separately, using an
approved channel independent of the archive delivery.

A checksum supplied beside the ZIP on the same website can reveal accidental
changes, but replacing both preserves their agreement. Matching a separately
trusted digest establishes the expected bytes, not publisher identity, safe code,
approval or truthful results. Do not replace a failed expected digest with one
calculated from the received ZIP.

The hash commands read ZIP bytes without extracting or executing them. Replace
the digest placeholder. Complete your transfer/source-approval review before
extraction. Use a receiver-controlled directory and do not
allow another process to change the archive between checking and extraction.

### Windows PowerShell

```powershell
$expected = 'REPLACE_WITH_INDEPENDENT_64_LOWERCASE_HEX'
$actual = (Get-FileHash -LiteralPath '.\pilot-starter.zip' -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actual -cne $expected) { throw 'Hash mismatch: do not open or extract' }
if (Test-Path -LiteralPath '.\fresh-pilot') { throw 'Choose a new destination' }
Expand-Archive -LiteralPath '.\pilot-starter.zip' -DestinationPath '.\fresh-pilot'
Set-Location '.\fresh-pilot\pilot-starter'
```

### macOS or Linux

Set the independent expected value, then use the hash command for your system:

```sh
expected='REPLACE_WITH_INDEPENDENT_64_LOWERCASE_HEX'
```

macOS:

```sh
actual=$(shasum -a 256 pilot-starter.zip | cut -d ' ' -f 1)
```

Linux:

```sh
actual=$(sha256sum pilot-starter.zip | cut -d ' ' -f 1)
```

Continue only on a match; `mkdir` refuses an existing destination:

```sh
if [ "$actual" = "$expected" ]; then
  mkdir fresh-pilot && unzip pilot-starter.zip -d fresh-pilot && cd fresh-pilot/pilot-starter
else
  printf '%s\n' 'Hash mismatch: do not open or extract'
fi
```

After the independent hash matches and review is complete, an approved built-in
graphical archive utility is also fine. Extract to a fresh location and open its
`pilot-starter/` folder. If no approved extractor is available, stop rather than
install one. See [Microsoft's hash reference](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/get-filehash).

## Inspect the trusted source before running it

You should now be inside `pilot-starter/`. Keep the original ZIP and retained digest.
Read this guide, `docs/PILOT_EXERCISE.md`, and the local source under `harness/tools/`
and `harness/src/`. Have the source reviewed through your normal approval process;
the ZIP hash is not a source-code audit. Do not run a substituted checker received
through an untrusted channel. Stop if verification failed or extraction was incomplete.

Only after that review, confirm your approved interpreter's version and generate
the fixed public practice form:

```sh
python3 --version
python3 -I -B -S harness/tools/pilot_exercise.py prepare --public-practice --out public-kit
```

On Windows, use the installed approved interpreter, for example:

```powershell
py -3.11 --version
py -3.11 -I -B -S harness/tools/pilot_exercise.py prepare --public-practice --out public-kit
```

These isolation flags suppress normal site-package initialization and bytecode
writes; they do not authenticate code or sandbox it. Existing output is refused.
Follow `docs/PILOT_EXERCISE.md` to retain the printed controls separately, verify
the kit and participant sheet before opening HTML, save responses, and replay scores.

After practice, try the two-review comparison in section 5 of `docs/PILOT_EXERCISE.md`.
Run `python3 -I -B -S harness/tools/pilot_exercise.py agreement-demo --out paired`.
Open `paired/comparison/review.html` to see how perfect agreement can conceal
every defect. Keep the generated coordinator materials separate from the worksheet.

The public-practice option reproduces the fixed form at
https://immu4989.github.io/awesome-agentic-usecases/pilot-starter/practice/index.html.
It is public, not a secret holdout. Ordinary `prepare` without that option generates
a distinct private form; public responses do not belong to it. Neither form proves
blinding or independent assessment. Share only the intended participant materials,
not coordinator controls or answers.

Use synthetic responses only. The offline worksheet has no upload or autosave;
responses exist only when explicitly downloaded. Do not enter personal identifiers,
private case data, employee evaluations or actual participant-study records.
Keep downloads separate from the kit. Successful verification demonstrates local
byte and scoring consistency—not competence, compliance, service benefit or approval.
