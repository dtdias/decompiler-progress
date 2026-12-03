# Final project report — Progress R-Code Decompiler

Data as of: 2026-12-03 (Stage 50, closeout; updated in Stages 51 and 52). Latest release: see `gh release view` or the releases page; while preparing Stage 52, v0.5.4 (planned; see the table row). `dev` and CI history: PROGRESSO §1 and `docs/progresso-historico.md`.

This report compares the product with the PRD (`PRD.md`) and separates what is proven from what is not. Each number has its source (`PROGRESSO.md` section, `docs/progresso-historico.md`, or a test/release). Where an item is not proven, the report says so. The Portuguese version is `docs/relatorio-final.md`; both carry the same content.

## 1. Product class (conclusion)

The product is a **R-code inspector with a partial reconstructor**. It:

- inspects `.r` files statically, without executing R-code (RF-02; RF-03 partial);
- recovers procedure names and signatures (RF-04);
- writes CP850 `.p` for a subset of procedures and FUNCTIONs of OpenEdge 12.2, with provenance and explicit non-compilability markers (RF-06, RF-07, RF-08, RF-11);
- validates compilation and behaviour only on the tested subset.

The product is **not a general `.r` to `.p` decompiler**. The PRD §11 "functional decompilation" gate is met only for the tested FUNCTION and procedure subset (§4). PRD §14 forbids the commercial claim of a `.r` to `.p` decompiler until functional recovery beyond strings and signatures is proven. That claim must not be used in marketing material. The README already states "Não é um descompilador geral" (not a general decompiler).

## 2. Published releases

Source: `gh release list` (2026-12-03) and `docs/progresso-historico.md`.

| Version | Date (UTC) | State | Main content | Source |
|---|---|---|---|---|
| v0.1.0 | — | withdrawn | Pre-release with a false translation of `INITIAL` on parameters (v5/v6). Removed. | history, Stage 21 onwards |
| v0.1.1 | 2026-11-12 | pre-release | Inspector + partial reconstructor; decoder v7; no procedures. | `gh release list`; history |
| v0.2.0 | 2026-11-13 | release | "inspector + partial reconstructor" | `gh release list` |
| v0.2.1 | 2026-11-26 | release | GUI hang and usability fixes. SHA256SUMS with 2 binaries. | `gh release list`; history (PR #93/#94) |
| v0.3.0 | 2026-11-26 | release | Decoder v11 (HANDLE/COM-HANDLE). Gate v11: 882 SAME, 0 DIFF. | `gh release list`; PROGRESSO §1 Stages 29 (gate) and 30 (release) |
| v0.4.0 | 2026-11-27 | release | Decoder v13 (306 procedures). Gate v13: 2342 SAME, 0 DIFF. | `gh release list`; PROGRESSO §1 Stage 36 |
| v0.5.0 | 2026-11-27 | release | Decoder v14 (452 procedures). Gate: 2420 SAME, 0 DIFF. | `gh release list`; PROGRESSO §1 Stage 40 |
| v0.5.1 | 2026-12-02 | release | Cleaner output (the "not validated" notice removed from the `.p` tab, kept in the JSON). | `gh release list`; PROGRESSO §1 Stages 42/45 |
| v0.5.2 | 2026-12-02 13:59Z | `latest`, not pre-release | Version in the portable `.exe`; user guide pt-BR/en; CI for tests and build. | `gh release view v0.5.2`; PROGRESSO §1 Stage 47 |
| v0.5.3 | 2026-12-03 | `latest`, not pre-release | Final report and CI; product same as v0.5.2. | `gh release view v0.5.3`; PROGRESSO §1 Stage 51 |
| v0.5.4 | 2026-12-03 | `latest`, not pre-release (publication planned in Stage 52; if it aborts, the row reverts to "not published") | Application icon on the `.exe`, the installer and the window; product same as v0.5.3. | `gh release view v0.5.4`; PROGRESSO §1 Stage 52 |

v0.5.2 assets (`gh release view v0.5.2`): `progress-r-inspector-setup.exe` (47,888,192 B, sha256 `8c452429366e065697bd79b758488d02541b170319d3f5bc475c23f19e024539`); `progress-r-inspector.exe` (45,995,049 B, sha256 `3550a0ee7223cb8bd5d66d813076d961ba34222d4b68e90556a41c2716e881d3`); `SHA256SUMS.txt`.

Binaries are not signed (SmartScreen may warn). Installation homologation: Windows 11 (Sandbox, build 26100), `status: pass` for releases 0.3.0, 0.4.0, 0.5.0, 0.5.2 and 0.5.3 (PROGRESSO §1, respective stages; 0.5.3 in Stage 51). Windows 10 was not tested.

## 3. Functional requirements status (PRD §6)

Legend: **met** = acceptance criterion met with evidence; **partial** = met in part, limit described; **not met** = not implemented; **blocked** = depends on external action.

| ID | Prio | Requirement (summary) | Status | Evidence | Limit |
|---|---|---|---|---|---|
| RF-01 | P0 | Add/remove `.r`, folder, drag and drop; list with path, size, status; invalid entries with a clear message | met | `gui/main_window.py` (`dragEnterEvent` line 809, `dropEvent` line 815); `tests/test_gui_smoke.py`, `tests/test_input_model.py` | GUI verified offscreen and in Sandbox; no measurement of real user operation |
| RF-02 | P0 | Static inspection: SHA-256, header in hex, strings, references, with offsets | met | `inspection_service.py`; `tests/test_detector.py`; JSON report | — |
| RF-03 | P0 | Version/family/codepage with evidence, or `unknown` | partial | Version by header signature proven on a synthetic holdout (PROGRESSO §6) | Input codepage and authorship not proven; only the OpenEdge 12.2 profile |
| RF-04 | P0 | With `matador.r`, identify the 12 names; unknown numeric types stay uninterpreted | met | `tests/test_corpus.py` (`test_matador_has_twelve_structural_procedure_names`; source oracle with 12 markers) | Test needs `referencias/` (skipped in CI, runs locally) |
| RF-05 | P0 | Batch mode and logs: progress, independent result per file, failure diagnostics | met | `inspection_service.py` (`inspect_batch`, `cancel_event`, `InspectionProgress`); GUI | Cancellation only between stages of one run (PROGRESSO §6, pending) |
| RF-06 | P0 | CP850 export without silent substitution | met | `encoding.py`; `tests/test_encoding.py`; `tests/test_assign_decoder.py` (exact bytes; refusal of characters outside CP850) | — |
| RF-07 | P0 | Provenance: offsets, rule/parser, confidence | met | JSON report (`procedure_type_provenance`, `result_class`, `behaviour_evidence`) | Confidence is a class, not a probability |
| RF-08 | P0 | Honest output: no unproven ABL; undecidable fragments flagged | met, with caveat | Refusal of unproven units (`tests/test_function_gate.py`, named refusals). The `.p` header keeps `Result: PARTIAL NON-COMPILABLE` (`reconstruction.py:263`) and the documentary marking (`reconstruction.py:265-267`: "reading aid, not verified source-code or functional decompilation"; "Unknown instruction bodies are never fabricated"), plus the classification in the JSON (`behaviour_evidence`, `result_class`) | Stage 42 removed the "not validated" notice from the `.p` tab (decision of 2026-12-01); the classification remains in the JSON |
| RF-09 | P1 | Segment and opcode parser per version, verifiable on samples | partial | Record layout measured by controlled OpenEdge 12.2 compilations (Stages 29–44; `PROGRESSO.md` §3) | Only OpenEdge 12.2 normal; every new opcode needs its own proof |
| RF-10 | P1 | Control: IF/THEN/ELSE, DO, FOR EACH, ASSIGN, RUN, expressions, with tests per construct | partial | IF/ELSE, DO, DO TO/BY, DO WHILE, LEAVE/NEXT, REPEAT, CASE, ASSIGN, expressions, internal RUN (`PROGRESSO.md` §3, v5–v7, v12) | FOR EACH not reconstructed (layout not derived; Stage 43); external and dynamic RUN refused; no database |
| RF-11 | P1 | Generate `.p` from IR; keep proven logic; mark compilability | partial | `reconstruction.py`; `Result: PARTIAL NON-COMPILABLE`, or `compilation-validated` when OpenEdge is configured | Only for the proven subset |
| RF-12 | P1 | Index `referencias/` recursively; match `.p`/`.w` with `.r`; orphans, ambiguities; never fake with the source | partial | `corpus.py` (`index_corpus`, `match_corpus`, `inspect_corpus`); pairing of 390 `.r` (Stages 31, 39); integrity of 12,404 files read, 0 changes (Stage 39) | 12 divergent copies with no decision; 25 oracles only on a network share outside the product (PROGRESSO §3) |
| RF-13 | P1 | Optional OpenEdge validation in a configured temp directory; original untouched | met | `openedge.py`; `tests/test_generated_source_validation.py`; opt-in `PROGRESS_R_OPENEDGE_DLC` (Stages 40, 46) | OpenEdge 12.2 only; no database |
| RF-14 | P2 | Viewer: hexdump, segments, procedure tree, code, diff | partial | Tabs Metadados, Hexdump, Símbolos, Código .p, Evidências, Diferenças (binary diff between two `.r`, `gui/main_window.py:681`), Erros (`gui/main_window.py:259-265`) | No procedure tree or offset navigation (PROGRESSO §6, pending) |
| RF-15 | P2 | Multiple-version profiles, enabled only with a matching corpus | not met | One profile (OpenEdge 12.2, `profiles/*.json`) | No second profile; no corpus for another version |
| RF-16 | P0 | Persistent config in `%APPDATA%\ProgressRInspector\config.json`; default output `C:\` | met | `config.py` (`CONFIG_FILE_NAME`, `DEFAULT_OUTPUT_DIRECTORY = C:\`, reads `APPDATA`); `tests/test_config.py` | — |

Summary: P0 (RF-01 to RF-08, RF-16): 8 met (RF-08 with caveat), 1 partial (RF-03). P1 (RF-09 to RF-13): 4 partial (RF-09, RF-10, RF-11, RF-12), 1 met (RF-13). P2 (RF-14, RF-15): 1 partial (RF-14), 1 not met (RF-15).

## 4. MVP criteria (PRD §11)

| Criterion | Status | Evidence and limit |
|---|---|---|
| Recursive scan of `referencias/` with an index of pairs, orphans, ambiguities | partial | `corpus.py`; pairing in Stages 31/39 (see RF-12) |
| Open `matador.r` and detect the 12 names | met | `tests/test_corpus.py`; runs with the local corpus |
| SHA-256, offsets, possible codepages, structures | met; codepage partial | JSON report; input codepage not proven (RF-03) |
| 20 consecutive files without modifying originals; isolated failures | met | Product batch; integrity checked by hash in Stage 39 (12,404 files, 0 differences) |
| Reproducible reports; strings never marked as compilable | met | `result_class` in the JSON; class tests |
| CP850 bytes and accented characters confirmed by test | met | `tests/test_encoding.py`; `tests/test_function_reconstruction.py` |
| Initialisable `.exe` on the target Windows | met, Windows 11 | `build_release.ps1`; `--self-test` in CI; Windows 11 Sandbox `pass` |
| Inno Setup installer installable on a clean Windows | met, Windows 11 | Windows 11 Sandbox `pass` (Stages 46, 47); Windows 10 not tested |
| **Functional decompilation gate** | met for the subset only | Recompilation and behaviour comparison for `dvbb01`, `dvcs05b`, `dvcs05c`, `dvpd01t` (PROGRESSO §3). Not met for the whole program. |

Gate numbers (PROGRESSO §1, Stage 40; kept in Stage 45): 452 procedures and 20 functions decoded; 2420 SAME and 0 DIFF; 252 `same` units = 28 with observable logic + 224 without observable logic. Caveats stated by the project itself: 78 `SAME` of the `local-exit` rule are vacuous (no parameters, return value or messages); APPLY has no behavioural validation; 146 `pi-trata-state`/`state-changed` are no-ops. The 2420 SAME results are not all behaviour validation.

## 5. Roadmap (PRD §12) and definition of done (PRD §14)

| Phase | PRD condition | Status |
|---|---|---|
| 0 — Feasibility | Evidence of stable structures beyond strings | met with an honest closeout: native blocker recorded (`PROGRESSO.md` §6, `docs/phase-0-closeout.md`) |
| 1 — Desktop MVP | Tests RF-01 to RF-08 and RF-16 | met with caveats: Stage 26 (`PROGRESSO.md` §1; audit APROVADO COM RESSALVAS on 2026-11-13; Windows 11 Sandbox homologation `pass`); RF-03 partial; Windows 10 and digital signature pending (user-dependent) |
| 2 — Initial reconstruction | Minimal recompilable cases | met for the subset (4 recompilable and compared cases) |
| 3 — Expansion | Improvements validated against independent pairs | **not met; closed** by decision of Stage 45 (2026-12-02) |
| 4 — Production | Installer, documentation, diagnostics, per-version regression; homologation by users and target environment | partial: installer, user guide, CI and Sandbox delivered; diagnostics for support pending; user and Windows 10 homologation blocked by user action |

PRD §14 (done): executable and installer produced (yes); responsive interface with batch and persistent config (yes, with RF-14 limit); reproducible records (yes); safe CP850 export (yes); transparency about the reconstruction level (yes: headers, `result_class`, reports); package without `.gitignore` files or corpus (checked by `verify_release.py`, allowlist); decompiler claim not allowed (see §1). Conclusion: PRD §14 is met for the partial inspector/reconstructor version. The commercial decompilation claim is not allowed.

## 6. Decoder state

- Decoder v14 (frozen by hash `3DA9AF58…`; PROGRESSO §1, Stage 37 round b). Gate `gate-product-v14`: see §4.
- Decodes: FUNCTION and procedures in the proven subset (IF/ELSE, DO, loops, ASSIGN, arithmetic, logical and string expressions listed in `PROGRESSO.md` §3); parameters and locals with restricted `INITIAL`; `HANDLE` as an equivalent of `WIDGET-HANDLE`; `APPLY event TO THIS-PROCEDURE` with a literal event (with `:U` when present).
- Refuses with a named reason: FOR EACH, FIND with WHERE, buffers, transactions, external/dynamic `RUN`, references to widgets and static frames, module globals, `NO-ERROR`, `EXTENT`, handle attributes outside the verified list, multiple APPLY, variable event, and `unsupported statement record`.

## 7. Why expansion was closed

Decision recorded in Stage 45 (2026-12-02). Reason: between Stages 34 and 44, each isolated construct with a proven layout gained zero or almost zero procedures.

- Stage 34 (`0x9D`, `SESSION`/handle object): 306 → 306 decoded procedures (no gain).
- Stage 35 (global scope): 0 procedures gained; the module-table hypothesis was rejected on the real corpus (32 of 281 files validated).
- Stage 37 (programs without screens): 6 completable procedures even if all unknown statements were released; gain per isolated construct = 0.
- Stage 38 (observable validation): of 475 refused observable units, only 104 have an oracle and only 13 do not depend on a database; gain ceiling without a database = 3 units per construct.
- Stage 43 (FIND, FOR EACH): FIND alone = gain 0; FOR EACH = `condition handler layout`, not derived.
- Stage 44 (curve of proven sizes): the 24 ceiling procedures with proven sizes complete 0; below the threshold of 10 to run Phase B.

Remaining blockers: screens (`0x72`, `0x212f`, static frame object), database (FOR EACH, FIND with WHERE, `condition handler layout`), and SYSTEM-DIALOG (size depends on clauses).

## 8. Where to resume (if a new phase is opened)

Only with a new holdout and proof by controlled compilation (`PROGRESSO.md` §1, Stage 45):

1. `0x212f` (handle attribute; blocks 5 object procedures in the ceiling): measure on a real `.r`, not synthetic (the synthetic did not reproduce the block).
2. SYSTEM-DIALOG by clause: size 88 is 1 real case; clauses change the size.
3. FIND with WHERE: 240/288/296 depending on the expression; no rule.
4. FOR EACH: `condition handler layout`; `0x73`/`0x102f` not confirmed.
5. Not measured: `0x75`, `0x202f`, `0x56`, `0x24`, `0x0`, `0x4008`.

Proven sizes (Stage 44): FIND without WHERE 224; CREATE 24; DELETE 32; MESSAGE 1 arg 88; OUTPUT TO 112; OUTPUT CLOSE 32; PUT 64.

Database validation requires OpenEdge 12.2 database utilities and a test database outside the repository (PROGRESSO §4, Stage 38, item "(b) validate database with a test database"). Without them, no rule with FIND/FOR EACH has validated behaviour.

## 9. Pending items that depend on the user

| Pending item | What to do | What it unlocks |
|---|---|---|
| Windows 10 test | Install the v0.5.2 installer on a clean Windows 10 machine and record the result (same script as the Sandbox homologation) | Declaring Windows 10 support (RF-16, PRD §14, Phase 4) |
| Digital signature | Provide a code-signing certificate; the build (`build_release.ps1`) then signs `.exe` and installer | Removes the SmartScreen warning; meets distribution expectations |
| User homologation | Real users run the usage script (`docs/user-guide.md`) and report issues | Phase 4 (condition "homologation by users and target environment") |
| OpenEdge 12.2 database utilities (optional) | Provide an installation with database utilities and a test database outside the repo | Behavioural validation of FIND/FOR EACH; resuming decoder expansion with database |
| Support diagnostics (optional) | Decide the format of a sanitised diagnostic report | Pending Phase 4 item |

## 10. How to maintain and resume

- Operating rules: `AGENTS.md` (scope and gates in `PRD.md`; state in `PROGRESSO.md` §1, §3, §4; do not read the large docs whole).
- Tests: `PYTHONPATH=src python -m unittest discover -s tests -v` with `QT_QPA_PLATFORM=offscreen` for the GUI. Checks: `python -m compileall -q src tests packaging` and `git diff --check`. Opt-in OpenEdge: `PROGRESS_R_OPENEDGE_DLC=<DLC>`; opt-in evidence gate: `PROGRESS_R_EVIDENCE_GATE=1`.
- Build: `powershell -File packaging\build_release.ps1 -Version <x.y.z>` (produces `.exe` and installer; `verify_release.py` checks allowlist and version).
- Release (procedure used for v0.2.1 to v0.5.2): branch `stage/<n>-release-<x.y.z>`; version in `pyproject.toml` (single source); local build; `--self-test`; Sandbox homologation; PR → `dev` (merge commit); PR `dev` → `main` (merge commit); annotated tag; GitHub release publication with `SHA256SUMS.txt` (`gh release`). No publication step without explicit user authorisation.
- CI (`.github/workflows/ci.yml`): `tests` job (compileall, suite, `git diff --check` on PRs) and `build` job (internal artifacts, 7 days, not releases). Actions pinned by SHA; dependencies with hashes; Python 3.13.3 in both jobs.
- Evidence (manifests, logs, hashes, stage reports): a `progress-r-evidence` folder in the user profile, outside the repository, referenced from `PROGRESSO.md` and `docs/progresso-historico.md`. `referencias/` is read-only and not versioned.

## 11. Declared limits

- Tested on Windows 11 (Sandbox, build 26100). Windows 10 not tested.
- Binaries not signed. Builds are not bit-reproducible (hashes differ between builds).
- OpenEdge 12.2 only; no database.
- Functional gate restricted to the tested subset; not a general decompiler.
- No behavioural validation exists for APPLY and handles (PROGRESSO §1, Stages 37 and 29).
- The reference corpus is not distributed with the product or the repository.
