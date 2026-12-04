# Final project report — Progress R-Code Decompiler

- **Data as of:** 2026-12-03 (Stage 50, closeout; updated in Stages 51 and 52).
- **Latest release:** see `gh release view` or the releases page; while preparing Stage 52, v0.5.4 (planned; see the table row).
- **`dev` and CI history:** PROGRESSO §1 and `docs/progresso-historico.md`.
- **Portuguese version:** `docs/relatorio-final.md`.

This report compares the product with the PRD (`PRD.md`) and separates what is proven from what is not. Each number has its source (a `PROGRESSO.md` section, `docs/progresso-historico.md`, or a test/release). Where an item is not proven, the report says so.

## Summary in 1 minute

- **What it is:** an R-code inspector with a partial reconstructor. It is not a general decompiler.
- **What it delivers:** static inspection of `.r` (SHA-256, offsets, strings); procedure names and signatures; CP850 `.p` for a subset of procedures and FUNCTIONs of OpenEdge 12.2, with provenance and non-compilability markers.
- **What it does not deliver:** general decompilation; FOR EACH, FIND with WHERE, buffers, transactions and external/dynamic RUN (refused); validation with a database.
- **Status:** the functional decompilation gate is met only for the tested subset. Phases 0, 1 and 2 are met (with caveats or on the tested subset); Phase 3 is not met and closed; Phase 4 is partial.
- **Releases:** see §2. The v0.5.4 publication is planned for Stage 52; if it aborts, the row reverts to "not published".
- **Key limit:** PRD §14 forbids the claim of a `.r` to `.p` decompiler. Do not use that claim.
- **Pending user items:** Windows 10 test, digital signature and user homologation; optional: database utilities and support diagnostics (§9).

## Contents

1. [Product class (conclusion)](#1-product-class-conclusion)
2. [Published releases](#2-published-releases)
3. [Status of functional requirements (PRD §6)](#3-status-of-functional-requirements-prd-6)
4. [MVP criteria (PRD §11)](#4-mvp-criteria-prd-11)
5. [Roadmap (PRD §12) and definition of done (PRD §14)](#5-roadmap-prd-12-and-definition-of-done-prd-14)
6. [Decoder state](#6-decoder-state)
7. [Why expansion was closed](#7-why-expansion-was-closed)
8. [Where to resume (if a new phase is opened)](#8-where-to-resume-if-a-new-phase-is-opened)
9. [Pending items that depend on the user](#9-pending-items-that-depend-on-the-user)
10. [How to maintain and resume](#10-how-to-maintain-and-resume)
11. [Declared limits](#11-declared-limits)
12. [Glossary](#12-glossary)

## 1. Product class (conclusion)

The product is an **R-code inspector with a partial reconstructor**. It:

- inspects `.r` files statically, without executing R-code (RF-02; RF-03 partial);
- recovers procedure names and signatures (RF-04);
- writes CP850 `.p` for a subset of procedures and FUNCTIONs of OpenEdge 12.2, with provenance and non-compilability markers (RF-06, RF-07, RF-08, RF-11);
- validates compilation and behaviour only on the tested subset.

The product is **not a general `.r` to `.p` decompiler**. The PRD §11 "functional decompilation" gate is met only for the tested FUNCTION and procedure subset (see §4).

About publicity:

- PRD §14 forbids the commercial claim of a "`.r` to `.p` decompiler" until functional recovery beyond strings and signatures is proven.
- That claim must not be used in marketing material.
- The README already states "Não é um descompilador geral" (not a general decompiler) in its limitations section.

## 2. Published releases

Source: `gh release list` (2026-12-03) and `docs/progresso-historico.md`.

| Version | Date (UTC) | State | Main content | Source |
|---|---|---|---|---|
| v0.1.0 | — | withdrawn | Pre-release with a false translation of `INITIAL` on parameters (v5/v6). Removed. | history, Stage 21 onwards |
| v0.1.1 | 2026-11-12 | pre-release | Inspector + partial reconstructor; decoder v7; no procedures. | `gh release list`; history |
| v0.2.0 | 2026-11-13 | release | "inspector + partial reconstructor" | `gh release list` |
| v0.2.1 | 2026-11-26 | release | GUI hang and usability fixes. SHA256SUMS with 2 binaries. | `gh release list`; history (PR #93/#94) |
| v0.3.0 | 2026-11-26 | release | Decoder v11 (HANDLE/COM-HANDLE). Gate v11: 882 SAME, 0 DIFF. | `gh release list`; PROGRESSO §1 Stages 29 (gate) and 30 (release) |
| v0.4.0 | 2026-11-27 | release | Decoder v13 (306 procedures). Gate v13: 2,342 SAME, 0 DIFF. | `gh release list`; PROGRESSO §1 Stage 36 |
| v0.5.0 | 2026-11-27 | release | Decoder v14 (452 procedures). Gate: 2,420 SAME, 0 DIFF. | `gh release list`; PROGRESSO §1 Stage 40 |
| v0.5.1 | 2026-12-02 | release | Cleaner output (the "not validated" notice removed from the `.p` tab, kept in the JSON). | `gh release list`; PROGRESSO §1 Stages 42/45 |
| v0.5.2 | 2026-12-02 13:59Z | `latest`, not pre-release | Version in the portable `.exe`; user guide pt-BR/en; CI for tests and build. | `gh release view v0.5.2`; PROGRESSO §1 Stage 47 |
| v0.5.3 | 2026-12-03 | `latest`, not pre-release | Final report and CI; product same as v0.5.2. | `gh release view v0.5.3`; PROGRESSO §1 Stage 51 |
| v0.5.4 | 2026-12-03 | `latest`, not pre-release (see note 1) | Application icon on the `.exe`, the installer and the window; product same as v0.5.3. | `gh release view v0.5.4`; PROGRESSO §1 Stage 52 |

Note 1: the v0.5.4 publication is planned for Stage 52. If it aborts, the row reverts to "not published".

Assets of v0.5.2 (`gh release view v0.5.2`):

- `progress-r-inspector-setup.exe`: 47,888,192 B; sha256 `8c452429366e065697bd79b758488d02541b170319d3f5bc475c23f19e024539`
- `progress-r-inspector.exe`: 45,995,049 B; sha256 `3550a0ee7223cb8bd5d66d813076d961ba34222d4b68e90556a41c2716e881d3`
- `SHA256SUMS.txt`

### Binaries and homologation

- The binaries are not signed (SmartScreen may warn).
- Installation homologation: Windows 11 (Sandbox, build 26100), `status: pass` for releases 0.3.0, 0.4.0, 0.5.0, 0.5.2 and 0.5.3 (PROGRESSO §1, respective stages; 0.5.3 in Stage 51).
- Windows 10 was not tested.

## 3. Status of functional requirements (PRD §6)

Legend: **Met** = acceptance criterion met with evidence; **Partial** = met in part, limit described; **Not met** = not implemented; **Blocked** = depends on external action.

| ID | Prio | Requirement (summary) | Status |
|---|---|---|---|
| RF-01 | P0 | Add/remove `.r`, folder, drag and drop; list with path, size, status; invalid entries with a message | Met |
| RF-02 | P0 | Static inspection: SHA-256, header in hex, strings, references, with offsets | Met |
| RF-03 | P0 | Version/family/codepage with evidence, or `unknown` | Partial |
| RF-04 | P0 | With `matador.r`, identify the 12 names; uninterpreted types stay as they are | Met |
| RF-05 | P0 | Batch and logs: progress, independent result per file, failure diagnostics | Met |
| RF-06 | P0 | CP850 export without silent substitution | Met |
| RF-07 | P0 | Provenance: offsets, rule/parser, confidence | Met |
| RF-08 | P0 | Honest output: no unproven ABL; undecidable fragments flagged | Met (with caveat) |
| RF-09 | P1 | Segment and opcode parser per version, verifiable on samples | Partial |
| RF-10 | P1 | Control: IF/THEN/ELSE, DO, FOR EACH, ASSIGN, RUN, expressions, with tests per construct | Partial |
| RF-11 | P1 | Generate `.p` from IR; keep proven logic; mark compilability | Partial |
| RF-12 | P1 | Index `referencias/` recursively; `.p`/`.w` × `.r` pairs; orphans, ambiguities; never fake with source | Partial |
| RF-13 | P1 | Optional OpenEdge validation in a configured temp directory; original untouched | Met |
| RF-14 | P2 | Viewer: hexdump, segments, procedure tree, code, diff | Partial |
| RF-15 | P2 | Multiple-version profiles, enabled only with a corpus | Not met |
| RF-16 | P0 | Persistent config in `%APPDATA%\ProgressRInspector\config.json`; default output `C:\` | Met |

### Evidence and limits per requirement

- **RF-01 — Met**
  - Evidence: `gui/main_window.py` (`dragEnterEvent` line 809, `dropEvent` line 815); `tests/test_gui_smoke.py`, `tests/test_input_model.py`.
  - Limit: GUI verified offscreen and in Sandbox; no measurement of real user operation.
- **RF-02 — Met**
  - Evidence: `inspection_service.py`; `tests/test_detector.py`; JSON report.
  - Limit: —
- **RF-03 — Partial**
  - Evidence: version by header signature proven on a synthetic holdout (PROGRESSO §6).
  - Limit: input codepage and authorship not proven; only the OpenEdge 12.2 profile.
- **RF-04 — Met**
  - Evidence: `tests/test_corpus.py` (`test_matador_has_twelve_structural_procedure_names`, source oracle with 12 markers).
  - Limit: the test needs `referencias/` (skipped in CI, runs locally).
- **RF-05 — Met**
  - Evidence: `inspection_service.py` (`inspect_batch`, `cancel_event`, `InspectionProgress`); GUI.
  - Limit: cancellation only between stages of one run (PROGRESSO §6, pending).
- **RF-06 — Met**
  - Evidence: `encoding.py`; `tests/test_encoding.py`; `tests/test_assign_decoder.py` (exact bytes; refusal of characters outside CP850).
  - Limit: —
- **RF-07 — Met**
  - Evidence: JSON report (`procedure_type_provenance`, `result_class`, `behaviour_evidence`).
  - Limit: confidence is a class, not a probability.
- **RF-08 — Met (with caveat)**
  - Evidence: refusal of unproven units (`tests/test_function_gate.py`, named refusals). The `.p` header keeps `Result: PARTIAL NON-COMPILABLE` (`reconstruction.py:263`) and the documentary marking (`reconstruction.py:265-267`: "reading aid, not verified source-code or functional decompilation"; "Unknown instruction bodies are never fabricated"), plus the classification in the JSON (`behaviour_evidence`, `result_class`).
  - Limit: Stage 42 removed the "not validated" notice from the `.p` tab (decision of 2026-12-01); the classification remains in the JSON.
- **RF-09 — Partial**
  - Evidence: record layout measured by controlled OpenEdge 12.2 compilations (Stages 29–44; `PROGRESSO.md` §3).
  - Limit: only OpenEdge 12.2 normal; every new opcode needs its own proof.
- **RF-10 — Partial**
  - Evidence: IF/ELSE, DO, DO TO/BY, DO WHILE, LEAVE/NEXT, REPEAT, CASE, ASSIGN, expressions, internal RUN (`PROGRESSO.md` §3, v5–v7, v12).
  - Limit: FOR EACH not reconstructed (layout not derived; Stage 43); external and dynamic RUN refused; no database.
- **RF-11 — Partial**
  - Evidence: `reconstruction.py`; `Result: PARTIAL NON-COMPILABLE`, or `compilation-validated` when OpenEdge is configured.
  - Limit: only for the proven subset.
- **RF-12 — Partial**
  - Evidence: `corpus.py` (`index_corpus`, `match_corpus`, `inspect_corpus`); pairing of 390 `.r` (Stages 31, 39); integrity of 12,404 files read, 0 changes (Stage 39).
  - Limit: 12 divergent copies with no decision; 25 oracles only on a network share outside the product (PROGRESSO §3).
- **RF-13 — Met**
  - Evidence: `openedge.py`; `tests/test_generated_source_validation.py`; opt-in `PROGRESS_R_OPENEDGE_DLC` (Stages 40, 46).
  - Limit: OpenEdge 12.2 only; no database.
- **RF-14 — Partial**
  - Evidence: tabs Metadados, Hexdump, Símbolos, Código .p, Evidências, Diferenças (binary diff between two `.r`, `gui/main_window.py:681`), Erros (`gui/main_window.py:259-265`).
  - Limit: no procedure tree or offset navigation (PROGRESSO §6, pending).
- **RF-15 — Not met**
  - Evidence: one profile (OpenEdge 12.2, `profiles/*.json`).
  - Limit: no second profile; no corpus for another version.
- **RF-16 — Met**
  - Evidence: `config.py` (`CONFIG_FILE_NAME`, `DEFAULT_OUTPUT_DIRECTORY = C:\`, reads `APPDATA`); `tests/test_config.py`.
  - Limit: —

Summary of RFs:

- **P0** (RF-01 to RF-08, RF-16): 8 met (RF-08 with caveat) and 1 partial (RF-03).
- **P1** (RF-09 to RF-13): 4 partial (RF-09, RF-10, RF-11, RF-12) and 1 met (RF-13).
- **P2** (RF-14, RF-15): 1 partial (RF-14) and 1 not met (RF-15).

## 4. MVP criteria (PRD §11)

| Criterion | Status | Evidence and limit |
|---|---|---|
| Recursive scan of `referencias/` with an index of pairs, orphans, ambiguities | Partial | `corpus.py`; pairing in Stages 31/39 (see RF-12) |
| Open `matador.r` and detect the 12 names | Met | `tests/test_corpus.py`; runs with the local corpus |
| SHA-256, offsets, possible codepages, structures | Met (codepage partial) | JSON report; input codepage not proven (RF-03) |
| 20 consecutive files without modifying originals; isolated failures | Met | Product batch; integrity checked by hash in Stage 39 (12,404 files, 0 differences) |
| Reproducible reports; strings never marked as compilable | Met | `result_class` in the JSON; class tests |
| CP850 bytes and accented characters confirmed by test | Met | `tests/test_encoding.py`; `tests/test_function_reconstruction.py` |
| `.exe` initialisable on the target Windows | Met (Windows 11) | `build_release.ps1`; `--self-test` in CI; Windows 11 Sandbox `pass` |
| Inno Setup installer installable on a clean Windows | Met (Windows 11) | Windows 11 Sandbox `pass` (Stages 46, 47); Windows 10 not tested |
| **Functional decompilation gate** | Met for the subset only | Recompilation and behaviour comparison for `dvbb01`, `dvcs05b`, `dvcs05c`, `dvpd01t` (PROGRESSO §3, bullet "No subconjunto testado de OpenEdge 12.2"). Not met for the whole program. |

### Gate numbers

Source: PROGRESSO §1, Stage 40; the same values were kept in Stage 45.

- Procedures and functions: 452 procedures and 20 functions decoded.
- Comparison: 2,420 SAME and 0 DIFF.
- `same` units: 252 = 28 with observable logic + 224 without observable logic.
- Caveats declared by the project itself:
  - 78 `SAME` of the `local-exit` rule are vacuous (no parameters, return value or messages);
  - APPLY has no behavioural validation;
  - 146 `pi-trata-state`/`state-changed` are no-ops.
- The 2,420 SAME results are not all behaviour validation.

## 5. Roadmap (PRD §12) and definition of done (PRD §14)

| Phase | PRD condition | Status |
|---|---|---|
| 0 — Feasibility | Evidence of stable structures beyond strings | Met (honest closeout) |
| 1 — Desktop MVP | Tests RF-01 to RF-08 and RF-16 | Met with caveats |
| 2 — Initial reconstruction | Minimal recompilable cases | Met on the subset |
| 3 — Expansion | Improvements validated against independent pairs | **Not met; closed** |
| 4 — Production | Installer, documentation, diagnostics, per-version regression; homologation by users and target environment | Partial |

Details per phase:

- Phase 0: native blocker recorded (`PROGRESSO.md` §6, `docs/phase-0-closeout.md`).
- Phase 1: Stage 26 (`PROGRESSO.md` §1; audit APROVADO COM RESSALVAS on 2026-11-13; Windows 11 Sandbox homologation `pass`). RF-03 partial. Windows 10 and digital signature pending (user-dependent).
- Phase 2: 4 recompilable and compared cases.
- Phase 3: decision of Stage 45 (2026-12-02).
- Phase 4: installer, user guide, CI and Sandbox delivered. Diagnostics for support pending. User and Windows 10 homologation blocked by user action.

### PRD §14 (definition of done)

- Executable and installer produced: yes.
- Responsive interface with batch and persistent config: yes, with the RF-14 limit.
- Reproducible records: yes.
- Safe CP850 export: yes.
- Transparency about the reconstruction level: yes (headers, `result_class`, reports).
- Package without `.gitignore` or corpus: checked by `verify_release.py` (allowlist).
- "Decompiler" claim: not allowed (see §1).

Conclusion: PRD §14 is met for the partial inspector/reconstructor version. The commercial decompilation claim is not allowed.

## 6. Decoder state

- Decoder v14, frozen by hash `3DA9AF58…` (PROGRESSO §1, Stage 37 round b). Gate `gate-product-v14`: see §4.
- Decodes:
  - FUNCTION and procedures of the proven subset (IF/ELSE, DO, loops, ASSIGN, arithmetic, logical and string expressions listed in `PROGRESSO.md` §3);
  - parameters and locals with restricted `INITIAL`;
  - `HANDLE` as an equivalent of `WIDGET-HANDLE`;
  - `APPLY event TO THIS-PROCEDURE` with a literal event (with `:U` when present).
- Refuses with a named reason:
  - FOR EACH, FIND with WHERE, buffers, transactions;
  - external/dynamic `RUN`, references to widgets and static frames, module globals;
  - `NO-ERROR`, `EXTENT`, handle attributes outside the verified list;
  - multiple APPLY, variable event and `unsupported statement record`.

## 7. Why expansion was closed

Decision recorded in Stage 45 (2026-12-02). Reason: between Stages 34 and 44, each isolated construct with a proven layout gained zero or almost zero procedures.

- Stage 34 (`0x9D`, `SESSION`/handle object): 306 → 306 decoded procedures (no gain).
- Stage 35 (global scope): 0 procedures gained; the module-table hypothesis was rejected on the real corpus (32 of 281 files validated).
- Stage 37 (programs without screens): 6 completable procedures even if all unknown statements were released; gain per isolated construct = 0.
- Stage 38 (observable validation): of 475 refused observable units, only 104 have an oracle and only 13 do not depend on a database; gain ceiling without a database = 3 units per construct.
- Stage 43 (FIND, FOR EACH): FIND alone = gain 0; FOR EACH = `condition handler layout`, not derived.
- Stage 44 (curve of proven sizes): the 24 ceiling procedures with proven sizes complete 0; below the threshold of 10 to run Phase B.

Remaining blockers:

- screens: `0x72`, `0x212f`, static frame object;
- database: FOR EACH, FIND with WHERE, `condition handler layout`;
- SYSTEM-DIALOG: size depends on clauses.

## 8. Where to resume (if a new phase is opened)

Only with a new holdout and proof by controlled compilation (`PROGRESSO.md` §1, Stage 45):

1. `0x212f` (handle attribute; blocks 5 object procedures in the ceiling): measure on a real `.r`, not synthetic (the synthetic one did not reproduce the block).
2. SYSTEM-DIALOG by clause: size 88 is 1 real case; clauses change the size.
3. FIND with WHERE: 240/288/296 depending on the expression; no rule.
4. FOR EACH: `condition handler layout`; `0x73`/`0x102f` not confirmed.
5. Not measured: `0x75`, `0x202f`, `0x56`, `0x24`, `0x0`, `0x4008`.

Proven sizes (Stage 44):

- FIND without WHERE: 224
- CREATE: 24
- DELETE: 32
- MESSAGE 1 arg: 88
- OUTPUT TO: 112
- OUTPUT CLOSE: 32
- PUT: 64

Database validation requires OpenEdge 12.2 database utilities and a test database outside the repository (`PROGRESSO.md` §4, Stage 38, item "(b) validar banco com base de dados de teste"). Without them, no rule with FIND/FOR EACH has validated behaviour.

## 9. Pending items that depend on the user

1. **Windows 10 test**
   - What to do: install the v0.5.2 installer on a clean Windows 10 machine and record the result (same script as the Sandbox homologation).
   - What it unlocks: declaring Windows 10 support (RF-16, PRD §14, Phase 4).
2. **Digital signature**
   - What to do: provide a code-signing certificate; the build (`build_release.ps1`) then signs the `.exe` and the installer.
   - What it unlocks: removes the SmartScreen warning; meets distribution expectations.
3. **User homologation**
   - What to do: real users run the usage script (`docs/user-guide.md`) and report issues.
   - What it unlocks: Phase 4 (condition "homologation by users and target environment").
4. **OpenEdge 12.2 database utilities** (optional)
   - What to do: provide an installation with database utilities and a test database outside the repo.
   - What it unlocks: behavioural validation of FIND/FOR EACH; resuming decoder expansion with a database.
5. **Support diagnostics** (optional)
   - What to do: decide the format of a sanitised diagnostic report.
   - What it unlocks: pending Phase 4 item.

## 10. How to maintain and resume

1. **Operating rules:** `AGENTS.md` (scope and gates in `PRD.md`; state in `PROGRESSO.md` §1, §3, §4; do not read the large docs whole).
2. **Tests:**

   ```
   PYTHONPATH=src python -m unittest discover -s tests -v
   ```

   - With `QT_QPA_PLATFORM=offscreen` for the GUI.
   - Checks: `python -m compileall -q src tests packaging` and `git diff --check`.
   - Opt-in OpenEdge: `PROGRESS_R_OPENEDGE_DLC=<DLC>`.
   - Opt-in evidence gate: `PROGRESS_R_EVIDENCE_GATE=1`.
3. **Build:**

   ```
   powershell -File packaging\build_release.ps1 -Version <x.y.z>
   ```

   Produces the `.exe` and the installer; `verify_release.py` checks the allowlist and the version.
4. **Release** (procedure used for v0.2.1 to v0.5.2):
   1. branch `stage/<n>-release-<x.y.z>`;
   2. version in `pyproject.toml` (single source);
   3. local build;
   4. `--self-test`;
   5. Sandbox homologation;
   6. PR → `dev` (merge commit);
   7. PR `dev` → `main` (merge commit);
   8. annotated tag;
   9. GitHub release publication with `SHA256SUMS.txt` (`gh release`).

   No publication step without explicit user authorisation.
5. **CI** (`.github/workflows/ci.yml`): `tests` job (compileall, suite, `git diff --check` on PRs) and `build` job (internal artifacts, 7 days, not releases). Actions pinned by SHA; dependencies with hashes; Python 3.13.3 in both jobs.
6. **Evidence** (manifests, logs, hashes, stage reports): a `progress-r-evidence` folder in the user profile, outside the repository, referenced from `PROGRESSO.md` and `docs/progresso-historico.md`. `referencias/` is read-only and not versioned.

## 11. Declared limits

- Tested on Windows 11 (Sandbox, build 26100). Windows 10 not tested.
- Binaries not signed. Builds are not bit-reproducible (hashes differ between builds).
- OpenEdge 12.2 only; no database.
- Functional gate restricted to the tested subset; not a general decompiler.
- No behavioural validation exists for APPLY and handles (PROGRESSO §1, Stages 37 and 29).
- The reference corpus is not distributed with the product or the repository.

## 12. Glossary

| Term | Meaning |
|---|---|
| PRD | Product requirements document (`PRD.md`). The `§` numbers refer to its sections. |
| PROGRESSO | Project state and plan record (`PROGRESSO.md`). |
| Stage (Etapa) | Numbered unit of the work plan, with its own branch and record. |
| R-code (`.r`) | Compiled Progress/OpenEdge binary. It is the product input. |
| `.p` / `.w` | ABL sources (pre-compilation). `.w` is the interface source. |
| ABL | Progress/OpenEdge programming language. |
| CP850 | Character encoding used in the `.p` output. |
| Decoder | Module that interprets R-code and recovers the code representation. Has a numbered version (e.g. v14). |
| IR | Intermediate representation used to generate the `.p`. |
| Gate | Verifiable acceptance criterion that must be met before moving on. |
| SAME / DIFF | Result of the comparison with the oracle: SAME = same result; DIFF = different result. |
| Oracle | Independent reference (`.p`/`.w` pair or compiled behaviour) used for validation. |
| Holdout | Set of samples kept apart, not used to tune a rule, to test generalisation. |
| Provenance | Record of the origin of each recovered element: offset, rule and confidence. |
| `result_class` | Result class: metadata, partial/non-compilable, compilable/unvalidated or compilation-validated. |
| Procedure / FUNCTION | ABL code units. |
| APPLY | ABL statement that fires an event on a widget or handle. |
| FIND / FOR EACH | ABL statements that read the database. |
| no-op | Statement with no effect. |
| SHA-256 | Hash used to verify file integrity. |
| DLC | OpenEdge installation directory (variable `PROGRESS_R_OPENEDGE_DLC`). |
| Opt-in | Feature or validation enabled only by explicit configuration. |
| Sandbox | Windows Sandbox: disposable environment used to homologate the installer. |
| SmartScreen | Windows filter that warns about unsigned executables. |
| Inno Setup | Tool that builds the installer. |
| CI | Continuous integration (GitHub Actions). |
| `latest` / pre-release | Release markers on GitHub. |
