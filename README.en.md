<p align="center">
  <a href="./README.md">Português</a> &nbsp;|&nbsp; <strong>English</strong>
</p>

<p align="center">
  <img src="docs/assets/readme-hero-en.svg" alt="Progress R-Code Inspector turns OpenEdge R-code into documentary .p source and reconstructed functions" width="100%" />
</p>

<p align="center">
  <strong>Open the <code>.r</code>. Understand what is inside.</strong><br />
  Structural inspector for Progress/OpenEdge R-code, with CP850 documentary source and behaviour-validated partial reconstruction of functions.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776ab?logo=python&logoColor=white" alt="Python 3.12+" />
  <img src="https://img.shields.io/badge/Desktop-PySide6-41cd52?logo=qt&logoColor=white" alt="PySide6" />
  <img src="https://img.shields.io/badge/OpenEdge-12.2-0e7490" alt="OpenEdge 12.2" />
  <img src="https://img.shields.io/badge/Output-CP850-164e63" alt="CP850 output" />
  <img src="https://img.shields.io/badge/release-v0.1.1%20pre--release-f59e0b" alt="v0.1.1 pre-release" />
  <img src="https://img.shields.io/badge/tests-588%20(10%20opt--in%20skipped)-047857" alt="588 tests; 10 opt-in skipped" />
</p>

<p align="center">
  <a href="https://github.com/dtdias/decompiler-progress/releases/tag/v0.1.1">Download v0.1.1</a>
  &nbsp;·&nbsp;
  <a href="#quick-start">Quick start</a>
  &nbsp;·&nbsp;
  <a href="#architecture">Architecture</a>
  &nbsp;·&nbsp;
  <a href="#functional-reconstruction">Functional reconstruction</a>
</p>

> This is an **inspector and partial reconstructor**, not a general decompiler. Everything it recovers carries provenance (offset, rule, confidence). Anything outside the proven domain is refused, never guessed.

## Why it exists

Legacy Progress/OpenEdge systems often survive only as compiled R-code: the original `.p` is lost, outdated, or nobody knows which version produced the `.r` running in production. Opening that binary and answering "what does this program do?" needs a dedicated tool.

Progress R-Code Inspector reads the `.r` as untrusted data, never executing it, and answers at three levels:

1. **Structure**: segments, procedures, functions, signatures and compiler version.
2. **Documentary source**: a CP850 `.p` with recovered text and metadata as comments.
3. **Functional reconstruction**: for a proven subset of the language, equivalent ABL code decoded from the `.r` alone.

## What it delivers

| Inspect | Document | Reconstruct |
| --- | --- | --- |
| Segments, procedure/function records, signatures, OpenEdge 12.2 version signature and a JSON report with provenance. | CP850 `.p` source (CRLF or LF) with recovered text and annotated metadata, with no silent encoding conversion. | Functions, internal procedures with/without `NO-UNDO` (tested `INPUT`/`OUTPUT`/`INPUT-OUTPUT` parameters, restricted `INITIAL`, RETURN with or without a value), and `ASSIGN var = literal.` family decoded from the binary, with optional compilation and behaviour validation. |

### Flow

```mermaid
flowchart LR
  A[.r file] --> B[Validate bounds<br/>and segments]
  B --> C[Structural inspection]
  C --> D[JSON report<br/>with provenance]
  C --> E[Documentary .p<br/>CP850]
  C --> F{FUNCTION/PROCEDURE<br/>in the proven domain?}
  F -- yes --> G[Decoder v9<br/>reconstructed ABL]
  F -- no --> H[Explicit refusal<br/>with reason]
  G --> I[Compile with OpenEdge<br/>optional]
```

### Included capabilities

- Defensive reading: offsets, lengths, segments and references are validated before use; R-code is never executed.
- Inspection of internal procedures, functions and signatures (parameters, types, return type).
- `.p` output is always CP850; characters that cannot be represented are rejected with their location, never replaced with `?`.
- Honest result classes: `metadata`, `partial/non-compilable`, `compilable/unvalidated`, `compilation-validated`.
- Optional compilation of generated sources with a user-configured OpenEdge (executable, DLC, WRKDIR) in an isolated temporary directory.
- Desktop application (PySide6) and CLI, with a Windows installer and a portable executable.
- Headless self-test of the packaged binary: `progress-r-inspector.exe --self-test INPUT.r OUTPUT_DIR`.

## Functional reconstruction

Decoder **v9** (OpenEdge 12.2, normal profile), including the tested FUNCTION subset and internal procedures with/without `NO-UNDO`. Rules were derived on synthetic programs, frozen by hash, and evaluated on independent sets.

**Supported:**

- `RETURN`, `IF … THEN … ELSE` (including `DO` blocks), `DO`, `DO v = a TO b [BY s]`, `DO WHILE`, `REPEAT`, `REPEAT WHILE`, and `REPEAT v = a TO b [BY s]` with default handlers.
- `CASE` with `WHEN`, `OR WHEN` and `OTHERWISE`, including `DO` branches and nested `CASE`.
- `LEAVE` and `NEXT`, including labels.
- Single and multiple `ASSIGN`.
- Arithmetic, comparison and logical expressions, including `MODULO`.
- Builtins `ASC`, `CHR`, `LEFT-TRIM`, `RIGHT-TRIM`, `ABSOLUTE`, `DECIMAL`, `NUM-ENTRIES`, `ENTRY`, `LOOKUP`, `FILL`, `R-INDEX`, `ROUND`, `TRUNCATE`, `MONTH`, `DAY`, `YEAR`, `WEEKDAY`, two-argument `TRIM`, `BEGINS`, `MATCHES`, `TRIM`, `SUBSTRING`, `CAPS`/`UPPER`, `LC`, `LENGTH`, `INDEX`, `INTEGER`, `STRING`, `REPLACE`.
- Unary `-` operator and multiple assignments in any position.
- Calls between functions, including `FORWARD` declarations.
- `INTEGER`, `CHARACTER`, `LOGICAL`, `DECIMAL` and `DATE` constants, and local variables with `INITIAL`.
- Frame checks: references outside the function/procedure frame (globals) are refused.
- Internal procedures with/without `NO-UNDO`, `INPUT`/`OUTPUT`/`INPUT-OUTPUT` parameters, parameterless procedures, and `RETURN` with or without a value, in tested cases.
- Parameter and local `INITIAL` values in UNDO and NO-UNDO areas: `INTEGER`, `CHARACTER`, `LOGICAL` and `?`, within the validated subset.
- UNDO/NO-UNDO storage areas and explicit procedure frames; global references are refused.

**Evidence:**

| Set | Result |
| --- | --- |
| Independent corpus | **882/882 SAME**, 0 DIFF; 25 procedures decoded, including `es0001rp:calcula-linhas`; 17 `no_oracle` (15 earlier + `es0001ttrp` and `es0002rp` without source) |
| Holdout-24 v9 | **86/86 SAME**, 0 DIFF; 7 correct refusals, 0 false acceptances; 1 conservative refusal (`h_mix`) |

```mermaid
flowchart LR
  R[Input .r] --> D[Decoder v9]
  D --> P[Reconstructed ABL]
  O[Original .p<br/>oracle only] --> H
  P --> H[Generated harness<br/>OpenEdge batch]
  H --> C{Same output and<br/>same messages?}
  C -- yes --> S[SAME]
  C -- no --> X[DIFF: reject rule]
```

The original `.p` is used only as a validation oracle; it is never copied into the output.

## Architecture

```mermaid
flowchart TD
  U[CLI / PySide6 desktop] --> S[inspection_service]
  S --> B[binary_reader + segments<br/>bounded reading]
  S --> P[procedure_records + procedure_targets<br/>structure]
  S --> F[function_decoder<br/>decoder v8: FUNCTION/PROCEDURE]
  S --> A[assign_decoder<br/>ASSIGN literal]
  S --> E[encoding + reconstruction<br/>CP850 .p]
  S --> R[report<br/>JSON with provenance]
  E --> V[openedge + generated_source_validation<br/>optional compilation]
  G[function_gate] --> F
  G --> V
```

Code lives in [`src/progress_decompiler/`](src/progress_decompiler/). Detection and compiler profiles live in [`profiles/`](src/progress_decompiler/profiles/). Windows packaging lives in [`packaging/`](packaging/).

## Stack

| Layer | Choice |
| --- | --- |
| Language | Python 3.12+ |
| Interface | PySide6 (desktop) and `argparse` (CLI) |
| Target | Progress OpenEdge 12.2 R-code |
| Output encoding | CP850, CRLF or LF |
| Validation | OpenEdge 12.2 in batch mode, optional and user-configured |
| Tests | Standard library `unittest` |
| Distribution | PyInstaller + Inno Setup |

## Quick start

### Requirements

- Windows with Python 3.12+.
- `PySide6` only for the desktop application (`pip install -e .[desktop]`).
- OpenEdge 12.2 is optional; without it the tool still inspects, documents and reconstructs, but does not promote results to `compilation-validated`.

### Use the binary

Download the `progress-r-inspector-setup.exe` installer or the portable `progress-r-inspector.exe` from [release v0.1.1](https://github.com/dtdias/decompiler-progress/releases/tag/v0.1.1). Check the hashes in `SHA256SUMS.txt`.

### Run from source

```powershell
$env:PYTHONPATH = "src"
python -m progress_decompiler --r-code path\program.r
python -m progress_decompiler --r-code path\program.r --output out\program.report.json --source-output out\program.p --line-ending crlf
python -m progress_decompiler.app
```

To compile the generated `.p` and promote the result to `compilation-validated`, pass the three OpenEdge parameters:

```powershell
python -m progress_decompiler --r-code path\program.r --output out\program.report.json `
  --openedge-executable C:\Progress\DLC122\bin\_progres.exe --openedge-dlc C:\Progress\DLC122 --openedge-wrkdir C:\temp\oe-work
```

In the desktop application, the OpenEdge executable and version are kept in the settings.

### Build the installer

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\build_release.ps1 -Version 0.1.1
```

Produces `dist\progress-r-inspector.exe` and `installer-output\progress-r-inspector-setup.exe`, verified by `packaging\verify_release.py`.

## Quality

```powershell
$env:PYTHONPATH = "src"; $env:QT_QPA_PLATFORM = "offscreen"
python -m unittest discover -s tests -v
python -m compileall -q src tests packaging
git diff --check
```

Current suite: 588 tests; 10 opt-in skipped. Tests that need local evidence or a real OpenEdge are opt-in (`PROGRESS_R_EVIDENCE_GATE=1`, `PROGRESS_R_OPENEDGE_DLC=...`). VS Code has F5 configurations for the suites and the desktop application.

## Privacy and operation

- Everything runs locally; no file is sent to external services.
- Input R-code is treated as untrusted data and is **never executed**.
- OpenEdge compilation only happens with explicit user configuration, in an isolated temporary directory.
- The behaviour gate runs only the harness generated by the tool, in batch mode and without a database.
- Reference files are read-only: they are never renamed, overwritten or rewritten.

## Documentation

- [`PRD.md`](PRD.md): product scope, phases and gates (Portuguese).
- [`PROGRESSO.md`](PROGRESSO.md): current state and staged plan (Portuguese).
- [`docs/progresso-historico.md`](docs/progresso-historico.md): history with evidence and hashes (Portuguese).
- [`docs/phase-1-verification.md`](docs/phase-1-verification.md): Phase 1 verification.
- [`docs/format-observations.md`](docs/format-observations.md): notes on the R-code format.
- [`AGENTS.md`](AGENTS.md): repository operating rules.

## Scope notes

- Not a general decompiler. Internal procedures with/without `NO-UNDO`, restricted `INITIAL` and no parameters are accepted only within the proven subset. `EXTENT`, `RUN`, global references, `INITIAL DATE/DECIMAL` in an UNDO area and functions with UNDO locals remain refused; `h_mix` is a conservative refusal. General procedure recovery is unproven. Decoder v8 in `main` dropped parameter `INITIAL` (fixed in v9); release v0.1.1 uses v7 and contains no procedure support. The main block, database access, explicit handlers, `TRANSACTION`, single-line `DO`, global/shared variables, `OUTPUT` parameters in FUNCTION, MIN-SIZE and untested builtins remain outside the proven domain.
- Pre-release v0.1.1 corresponds to decoder v7; it contains no procedure support. Phase 1 remains open.
- Behaviour equivalence is shown only for the tested input vectors.
- The Phase 1 gate is still open: installation homologation on a clean Windows is pending. That is why v0.1.1 is a pre-release.

---

Built so that legacy R-code can be read by people again.

Developed by **Daniel Trajano Dias** · [`@dtdias`](https://github.com/dtdias)
