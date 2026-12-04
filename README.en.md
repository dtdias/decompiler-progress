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
  <a href="https://github.com/dtdias/decompiler-progress/releases/latest/download/progress-r-inspector-setup.exe"><img src="https://img.shields.io/badge/Download%20Windows%20installer-16a34a?style=for-the-badge&logo=windows&logoColor=white" height="56" alt="Download Windows installer (latest version)" /></a>
</p>

<p align="center">
  <sub>
    <a href="https://github.com/dtdias/decompiler-progress/releases/latest/download/progress-r-inspector.exe">Portable executable (.exe)</a> &nbsp;·&nbsp;
    <a href="https://github.com/dtdias/decompiler-progress/releases/latest/download/SHA256SUMS.txt">SHA256SUMS</a> &nbsp;·&nbsp;
    <a href="https://github.com/dtdias/decompiler-progress/releases/latest">Release notes</a>
    <br />
    Requires GitHub login with access to the repository. Installer is unsigned: SmartScreen may ask for confirmation. Tested on Windows 11.
  </sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776ab?logo=python&logoColor=white" alt="Python 3.12+" />
  <img src="https://img.shields.io/badge/Desktop-PySide6-41cd52?logo=qt&logoColor=white" alt="PySide6" />
  <img src="https://img.shields.io/badge/OpenEdge-12.2-0e7490" alt="OpenEdge 12.2" />
  <img src="https://img.shields.io/badge/Output-CP850-164e63" alt="CP850 output" />
  <img src="https://img.shields.io/badge/release-v0.5.4-047857" alt="v0.5.4 release" />
  <img src="https://img.shields.io/badge/procedures%20decoded-452%20(corpus)-047857" alt="452 procedures decoded in the corpus; 2420 SAME, 0 DIFF" />
  <img src="https://img.shields.io/badge/corpus-2420%20SAME%20(78%20vacuous)%20%2F%200%20DIFF-047857" alt="Corpus gate v14: 2420 SAME (78 vacuous), 0 DIFF" />
  <img src="https://img.shields.io/badge/tests-720%20(23%20skipped)-047857" alt="720 tests" />
</p>

<p align="center">
  <a href="https://github.com/dtdias/decompiler-progress/releases/latest">Release page</a>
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
  F -- yes --> G[Decoder v10<br/>reconstructed ABL]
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

Decoder **v10** (OpenEdge 12.2, normal profile), including the tested FUNCTION subset and internal procedures with/without `NO-UNDO`. Rules were derived on synthetic programs, frozen by hash, and evaluated on independent sets.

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
- Internal `RUN` by constant CHARACTER procedure name, with compatible `INPUT`/`OUTPUT`/`INPUT-OUTPUT` arguments; zero-argument `RETURN-VALUE`; procedures without variable areas, in tested cases. Dependencies on unreconstructed procedures are recorded and not validated.
- Each `RUN` argument also requires root-node result type to match descriptor type. Intentional tightening beyond frozen v10; scan across equality sets and corpus found 0 mismatches.
- Constants `0x25` and references `0x22` accept equal external/internal types or observed `(5,4)` DECIMAL←INTEGER promotion; other pairs refuse. Intentional tightening beyond v10, only adding refusals.
- String expressions require CHARACTER root type; calls require return type matching callee signature. Constant/reference internal types are not universally compared to root: preflight found exceptions in artifacts.
- Parameter and local `INITIAL` values in UNDO and NO-UNDO areas: `INTEGER`, `CHARACTER`, `LOGICAL` and `?`, within the validated subset.
- UNDO/NO-UNDO storage areas and explicit procedure frames; global references are refused.

**Evidence:**

| Set | Result |
| --- | --- |
| Independent corpus v10 | **882/882 SAME**, 0 DIFF; 28 procedures decoded. Three new procedures (`dvcs04:main`, `dvcs04at:main`, `es00121:pi-excel-estilo`) have missing RUN dependencies and were not validated; 18 `no_oracle` |
| Holdout-25 v10 | **352/352 SAME**, 0 DIFF; 10 refusals, including 4 conservative STORE refusals for UNDO targets in NO-UNDO procedures |

```mermaid
flowchart LR
  R[Input .r] --> D[Decoder v10]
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
  S --> F[function_decoder<br/>decoder v10: FUNCTION/PROCEDURE]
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

> Private repository requires GitHub access and login. Per-user installer, unsigned; SmartScreen may warn. Tested only on Windows 11 (Sandbox, build 26100); other versions, including Windows 10, have not been verified. OpenEdge 12.2 optional.

### Requirements

- Windows with Python 3.12+.
- `PySide6` only for the desktop application (`pip install -e .[desktop]`).
- OpenEdge 12.2 is optional; without it the tool still inspects, documents and reconstructs, but does not promote results to `compilation-validated`.

### Use the binary

Download the [installer](https://github.com/dtdias/decompiler-progress/releases/latest/download/progress-r-inspector-setup.exe) or portable `progress-r-inspector.exe` from the [latest release](https://github.com/dtdias/decompiler-progress/releases/latest). Check the hashes in `SHA256SUMS.txt`.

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
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\build_release.ps1 -Version 0.5.4
```

Produces `dist\progress-r-inspector.exe` and `installer-output\progress-r-inspector-setup.exe`, verified by `packaging\verify_release.py`.

**CI build artifacts (internal testing):** the `build` job in `.github/workflows/ci.yml` runs on `windows-2025` after the tests, on push and PR to `dev` and `main`. It builds the same `.exe` and installer, runs the `.exe` `--self-test` on a synthetic input, and uploads `progress-r-inspector-ci-<sha>` (with `SHA256SUMS.txt`) as an Actions artifact for 7 days. These artifacts are for internal testing only: they are not releases, are not signed, and their hashes differ from the local build (the build is not reproducible). The release stays manual, after audit. Build dependencies are pinned by version and hash in `packaging\build-requirements.txt` (`pip install --require-hashes`); the CI uses Python 3.13.3 (same as the local build); actions are pinned by commit SHA. The CI `.exe` differs from the local one by 118,928 bytes (Stage 49); the origin of that residue is not proven.

### Icon

The application icon (rounded dark-teal square, white document with `</>`, amber magnifier) is applied to the `.exe` (PyInstaller), the installer (Inno Setup `SetupIconFile` and uninstall icon) and the Qt window. Editable source: `packaging\icon\progress-r-inspector-icon.vectorcraft` (VectorCraft); vector export: `packaging\icon\progress-r-inspector-icon.svg`; PNG renditions `packaging\icon\icon-<size>.png` (16 to 256 px, RGBA). `packaging\icon\progress-r-inspector.ico` and the packaged copy under `src\progress_decompiler\assets\` are generated by `python packaging\make_icon.py` (stdlib only); `--check` fails when they are stale, and `tests\test_app_icon.py` verifies the structure and bytes.

## Quality

```powershell
$env:PYTHONPATH = "src"; $env:QT_QPA_PLATFORM = "offscreen"
python -m unittest discover -s tests -p "test_*.py" -v
python -m compileall -q src tests packaging
git diff --check
```

Default suite (release 0.5.4, `stage/52-app-icon`; badge above): `Ran 720 tests in 131.891s`; `OK (skipped=23)` locally, with neither `PROGRESS_R_EVIDENCE_GATE` nor `PROGRESS_R_OPENEDGE_DLC` set. Release 0.5.3 history: `Ran 712 tests in 155.863s`, `OK (skipped=23)`. Opt-in run with `PROGRESS_R_EVIDENCE_GATE=1` and `PROGRESS_R_OPENEDGE_DLC=C:\Progress\DLC122` (0.5.3): `Ran 712 tests in 342.949s`; `OK (skipped=1)`. Release 0.5.2 history: `Ran 712 tests in 128.787s`, `OK (skipped=23)`; CI of PR #112 (`windows-latest`, no `referencias/`): `Ran 712 tests`, `OK (skipped=51)`. Release 0.5.1 history: `Ran 695 tests`, `OK (skipped=23)`. (skip: PowerShell syntax test, opt-in with `PROGRESS_R_TEST_POWERSHELL=1`). Decoder v11 opt-in equality depends on local evidence (`expr-29`), not versioned. Tests requiring local evidence or a real OpenEdge depend on these settings; `PROGRESS_R_OPENEDGE_DLC` must point to a valid installation for OpenEdge tests. VS Code has F5 configurations for the suites and the desktop application.

## Privacy and operation

- Everything runs locally; no file is sent to external services.
- Input R-code is treated as untrusted data and is **never executed**.
- OpenEdge compilation only happens with explicit user configuration, in an isolated temporary directory.
- The behaviour gate runs only the harness generated by the tool, in batch mode and without a database.
- Reference files are read-only: they are never renamed, overwritten or rewritten.

## Documentation

- [`PRD.md`](PRD.md): product scope, phases and gates (Portuguese).
- [`docs/final-report.md`](docs/final-report.md): final project report (status of each PRD requirement, limits, pending user actions). Portuguese version: [`docs/relatorio-final.md`](docs/relatorio-final.md).
- [`PROGRESSO.md`](PROGRESSO.md): current state and staged plan (Portuguese).
- [`docs/user-guide.md`](docs/user-guide.md): user guide (install, output folder, reading results, command line and limits). Portuguese version: [`docs/guia-de-uso.md`](docs/guia-de-uso.md).
- [`docs/progresso-historico.md`](docs/progresso-historico.md): history with evidence and hashes (Portuguese).
- [`docs/phase-1-verification.md`](docs/phase-1-verification.md): Phase 1 verification.
- [`docs/format-observations.md`](docs/format-observations.md): notes on the R-code format.
- [`AGENTS.md`](AGENTS.md): repository operating rules.

## Release 0.5.4

- New: the application icon on `progress-r-inspector.exe`, the installer (`progress-r-inspector-setup.exe`, wizard and uninstall icon), the shortcuts created by the installer and the window. Source and `## Icon` section above.
- Program and metrics equal to 0.5.3: same decoder (v14) and frozen rule; `gate-product-v14` (3317 units, 390 `.r`): 2420 SAME, 0 DIFF; 452 procedures and 20 functions; `same` 252 = 28 with observable logic + 224 without observable logic.
- Version: `pyproject.toml` 0.5.4 (single source); `progress-r-inspector.exe` FileVersion/ProductVersion 0.5.4; installer ProductVersion 0.5.4.
- Limits equal to 0.5.3: structural inspector with partial reconstructor, not a general decompiler; tested only on Windows 11 (Sandbox, build 26100); unsigned binaries (SmartScreen); user dependencies in the final report.
- Release assets: `progress-r-inspector-setup.exe`, `progress-r-inspector.exe` and `SHA256SUMS.txt`.

## Release 0.5.3

- Product equal to 0.5.2: same code in `src/` (decoder v14, frozen rule and `gate-product-v14` gate unchanged). Only the version changes, so the binaries can be told apart: `pyproject.toml` 0.5.3 (single source), `progress-r-inspector.exe` and installer with FileVersion/ProductVersion 0.5.3.
- New: final project report, [`docs/final-report.md`](docs/final-report.md) (en) and [`docs/relatorio-final.md`](docs/relatorio-final.md) (pt-BR), with the status of each PRD requirement, the limits and the pending user actions.
- CI: the `build` job produces the installer and `.exe` only as internal test artifacts (Stages 48 and 49). Build dependencies pinned by hash, Python 3.13.3, actions pinned by commit SHA. CI publishes no release.
- Metrics equal to 0.5.2: 452 procedures and 20 functions decoded; gate `gate-product-v14` (3317 units, 390 `.r`): 2420 SAME, 0 DIFF; `same` units: 252 = 28 with observable logic + 224 without observable logic.
- Limits equal to 0.5.2: the product is a structural inspector with a partial reconstructor, not a general decompiler; tested only on Windows 11 (Sandbox, build 26100); binaries unsigned (SmartScreen); user-dependent pending items are in the final report.
- Release assets: `progress-r-inspector-setup.exe`, `progress-r-inspector.exe` and `SHA256SUMS.txt`.

## Release 0.5.2

- Version in the portable `progress-r-inspector.exe`: FileVersion and ProductVersion come from `pyproject.toml` (single source), checked by `packaging\verify_release.py --product-exe`. The installer uses the same version.
- User guide: [`docs/user-guide.md`](docs/user-guide.md) (en) and [`docs/guia-de-uso.md`](docs/guia-de-uso.md) (pt-BR), linked from this README.
- CI: `.github/workflows/ci.yml` on `windows-2025`, Python 3.13, on push and PR to `dev` and `main`: compileall, default suite and `git diff --check`. Since Stage 48, the `build` job produces the installer and exe as internal test artifacts (7 days, unsigned, hashes differ from the local build); the release remains manual, from the audited local build.
- Decoder v14 and metrics equal to 0.5.x: 452 procedures and 20 functions decoded in the corpus; gate `gate-product-v14` (3317 units, 390 `.r`): 2420 SAME, 0 DIFF. `same` units: 252 = 28 with observable logic + 224 without observable logic.
- Limits (same as 0.5.1): `APPLY` without behavioural validation; multi-`APPLY`, variable event and static FRAME target remain refused; `CASE` decoded only when empty; screen programs blocked on the module-variable global scope; messages are not compared; tested only on Windows 11 (Sandbox, build 26100); binaries unsigned (SmartScreen); general functional decompilation gate not reached: the product is a partial reconstructor.
- Release assets: `progress-r-inspector-setup.exe`, `progress-r-inspector.exe` and `SHA256SUMS.txt`.

## Release 0.5.1

- Cleaner output: the not-validated notice (`BEHAVIOUR` comment, "compilation only") was removed from the generated `.p`, from the Code .p tab and from the logs. The classification stays in the JSON report: `procedure_type_provenance[].behaviour_evidence: none-for-rule` and `result_class`. The `.p` header keeps `Result: PARTIAL NON-COMPILABLE`.
- Decoder v14 and metrics equal to 0.5.0: 452 procedures and 20 functions decoded in the corpus; gate `gate-product-v14` (3317 units, 390 `.r`): 2420 SAME, 0 DIFF. `same` units: 252 = 28 with observable logic + 224 without observable logic (146 no-op `pi-trata-state`/`state-changed`, 78 vacuous `local-exit`).
- Stages 43 and 44 recorded (negative measurements, no product change): FIND gave no gain; SYSTEM-DIALOG and others have no proven size; FOR EACH has an underived layout and its gain was not measured. Decoder expansion is closed for now; the next focus is production (PRD Phase 4).
- Limits (same as 0.5.0): `APPLY` without behavioural validation (UI effect; the 78 vacuous `SAME` do not count); multi-`APPLY`, variable event and static FRAME target remain refused; `CASE` decoded only when empty; screen programs blocked on the module-variable global scope; messages are not compared; tested only on Windows 11 (Sandbox, build 26100); binaries unsigned (SmartScreen); the portable `.exe` has no version resource; general functional decompilation gate not reached: the product is a partial reconstructor.
- Release assets: `progress-r-inspector-setup.exe`, `progress-r-inspector.exe` and `SHA256SUMS.txt`.

## Release 0.5.0

- Decoder v14: statement `APPLY "CLOSE" TO THIS-PROCEDURE` or to a handle variable (literal event, with or without `:U`). Named refusals: static FRAME target, variable event (variable node), and two `APPLY` statements in the same procedure. Layout verified in 42 controlled OpenEdge 12.2 compilations (isolated temp).
- Procedures decoded in the corpus: 306 (v0.4.0, decoder v13) → 452 (v0.5.0, decoder v14, +146, all `local-exit`: 145 from screen programs and 1 ambiguous). Functions decoded: 20 → 20. Same units, comparison: `same` units 174 → 252 (procedures 155 → 233; functions 19 → 19).
- Gate `gate-product-v14` (3317 units, 390 `.r`): 2420 SAME, 0 DIFF; 164 `compiled` compilations; messages equal in 42 calls.
- Composition of the 252 `same` units: 9 procedures and 19 functions with observable logic; 146 `pi-trata-state`/`state-changed` with empty CASE (no-op); 78 vacuous `local-exit` (no parameter or return; the `APPLY` is not observed by the harness, `RV=V0:`, no messages). Total: 9 + 19 + 146 + 78 = 252. Summary: 224 of 252 `same` units have no observable logic (146 `pi-trata-state`/`state-changed` no-op + 78 vacuous `local-exit`); 28 observable (9 procedures + 19 functions). Class: 218 `no-oracle`; 2 `dependency-not-decoded`.
- Behavioural validation of `APPLY`: none. The 78 vacuous `SAME` results do not count as effect validation.
- Oracle pairing (stage 39, measurement): 218 decoded procedures without oracle. Candidate corrections would add up to +168 decoded and +21 refused observable units (17 depend on database code), but none is implemented in this release. Observable oracle gain (projection): 2 units, SAME not measured; 1 decoded observable without oracle gains nothing from any correction.
- Limits:
  - `APPLY` without behavioural validation (UI effect); multiple `APPLY`, variable event and static FRAME target remain refused.
  - `CASE` decoded only when empty.
  - `SESSION`/handle attributes: verified only in synthetic compilations.
  - Screen programs stay blocked on the global module-variable scope (stage 35); focus remains on programs without screen.
  - Real validation is limited by oracle (104 of the 475 refused observable units have an oracle; 91 depend on database code) and by database code (validating it needs a test database, out of scope).
  - Messages are not compared; the gate compares return values and parameters.
  - Holdout read in stages 38 and 39: the next decoder rule needs a new holdout.
  - Tested only on Windows 11 (Sandbox, build 26100); binaries unsigned (SmartScreen); the portable `.exe` has no version resource; the installer has ProductVersion `0.5.0` stored with padding spaces.
  - General functional decompilation gate not reached: the product is a partial reconstructor.

## Release 0.4.0 and scope notes

- Decoder v13: attribute references (`SESSION:DISPLAY-TYPE`, `handle:SCREEN-VALUE`, ...) decode only for a `SESSION` object or a handle variable, and only for compiled attribute ids. Handle as result and static objects (`FRAME x:HANDLE`) remain refused with the reason named. No decoded procedure in the corpus uses an attribute: the form is verified in synthetic OpenEdge 12.2 compilations.
- Decoder v14 adds `APPLY event TO THIS-PROCEDURE` and `APPLY event TO handle-variable` (statement record `0x1016`). The event string comes from the record's string node (`:U` when compiled that way); FRAME and other targets stay refused with a named reason. Procedures decoded in the corpus: 28 → 166 (v11) → 306 (v12) → 306 (v13, no gain) → 452 (v14, +146, all `local-exit` in screen programs; 78 `SAME` with no observable effect, 68 without oracle). Gate `gate-product-v14` (3317 units, 390 `.r`): 2420 SAME, 0 DIFF.
- Behaviour compared with the original (gate v14): 252 units `same` (233 procedures and 19 functions). Of these, 146 procedures are `pi-trata-state` (73) and their callers `state-changed` (73): `pi-trata-state` has an empty CASE, so the verified behaviour is a no-op and these SAME results do not prove CASE logic. Another 78 `local-exit` procedures (decoded in v14) are vacuous: they have no parameter or return value and the harness does not observe `APPLY` (`RV=V0:`, no messages). The remaining 9 are procedures compared for real.
- Classes (do not confuse): OpenEdge compilation (158 units compiled) is not behaviour. 150 `no-oracle` units are compile-only; 2 `dependency-not-decoded` do not count as validated.
- Messages are not compared: the gate compares return value and parameters; messages match in 42 calls.
- Limits: CASE only when empty; 25 oracles exist only on the network and 8 have a divergent copy, outside validation; handles refused beyond the compiled forms; screen programs remain blocked by global module-variable scope (Stage 35: investigation, no gain; focus moves to programs without screens).
- Notice: `HANDLE` is equivalent to `WIDGET-HANDLE` (indistinguishable in R-code); the `.p` marks `TYPE provenance` and `BEHAVIOUR` (compilation only); the report carries `procedure_type_provenance`.
- Tested only on Windows 11 (Sandbox, build 26100); other versions not verified. Unsigned binaries (SmartScreen); no clean CI; the portable `.exe` has no version resource. General functional decompilation gate not met.

## Release 0.3.0 (previous scope)

- Decoder v11: `HANDLE` (code 10) and `COM-HANDLE` (code 14) parameters and variables are reconstructed as declaration and assignment; unknown types are refused with the code named.
- Procedures decoded in the corpus: 28 → 166. Corpus gate: 882 SAME, 0 DIFF.
- 138 new procedures are compile-only (no behavioural comparison): 65 without oracle, 73 depend on `pi-trata-state`, not decoded.
- Notice: `HANDLE` is equivalent to `WIDGET-HANDLE` (indistinguishable in R-code); the `.p` marks `TYPE provenance` and `BEHAVIOUR` (compilation only); the report carries `procedure_type_provenance`.
- Tested only on Windows 11 (Sandbox, build 26100); other versions not verified. Unsigned binaries; no clean CI. General functional gate not met.

## Release 0.2.0 (previous scope)

- Includes structural inspection and partial reconstruction: `ASSIGN` family, `FUNCTION` subset and v10 procedure decoder with restricted internal `RUN`. Results classified as metadata, partial/non-compilable, compilable/unvalidated or compilation-validated; the last state requires configured OpenEdge validation.
- Procedures with missing `RUN` dependencies were not validated. Not a general decompiler; behaviour equivalence proven only for tested vectors. See [full notes](https://github.com/dtdias/decompiler-progress/releases/latest).

- Not a general decompiler. Internal procedures with/without `NO-UNDO`, restricted `INITIAL`, parameterless/area-less procedures, and internal `RUN` are accepted only within the proven subset. External/dynamic/VALUE/handle `RUN`, `NO-ERROR`, type incompatibilities/conversions, `EXTENT`, global references, `INITIAL DATE/DECIMAL` in an UNDO area and functions with UNDO locals remain refused. Three decoded corpus procedures have missing RUN dependencies and were not validated. General procedure recovery is unproven. The main block, database access, explicit handlers, `TRANSACTION`, single-line `DO`, global/shared variables, `OUTPUT` parameters in FUNCTION, MIN-SIZE and untested builtins remain outside the proven domain.
- Behaviour equivalence is shown only for the tested input vectors.
- Phase 1 gate met with caveats: tested only on Windows 11 (Sandbox, build 26100); other versions, including Windows 10, have not been verified. Unsigned, no clean CI; cancellation occurs between phases; codepage may be unknown. General functional decompilation gate not met.

---

Built so that legacy R-code can be read by people again.

Developed by **Daniel Trajano Dias** · [`@dtdias`](https://github.com/dtdias)
