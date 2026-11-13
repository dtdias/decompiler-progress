# Phase 1 Verification

## Scope

Phase 1 adds a PySide6 desktop shell around the structural inspector and a
documentary text-recovery output. It does not add opcode decoding,
procedure-body recovery, IR, or functional source reconstruction.

## Implemented

- `.r` file and recursive-folder collection with duplicate and invalid-input diagnostics.
- Read-only batch service with per-item results, progress callbacks, cancellation state, and report conflict policy.
- Corpus inspection cache for one service batch.
- Conservative family/version/codepage detector returning `unknown` when no verified rule exists.
- PySide6 queue, drag/drop, all 7 PRD Section 7 detail tabs (Metadados, Hexdump, Símbolos, Código `.p`, Evidências, Diferenças, Erros), help dialog, logs, progress, cancel, output selection, and report export.
- Persistent config at `%APPDATA%\ProgressRInspector\config.json` with `C:\` output default.
- CLI and desktop inspection work without a reference corpus; `--corpus` remains an internal research option.
- Internal `--inspect-corpus` exports recursive corpus coverage without exposing the corpus through desktop/product configuration.
- Main page keeps output, recursion, and conflict controls; evidence tabs show inspected-file facts only.
- CP850 writer remains strict; metadata-only inspections never emit `.p` source.
- Python module entrypoint: `python -m progress_decompiler`.
- Desktop console entrypoint: `progress-r-desktop`.
- PyInstaller spec at `packaging/progress_r_inspector.spec`.
- Inno Setup script at `packaging/installer.iss` and release script at `packaging/build_release.ps1`.
- Bounded 256-byte hexdump with offsets and ASCII rendering; bytes remain non-semantic evidence.
- Desktop settings persist the R-code profile and optional OpenEdge executable/version without invoking OpenEdge.
- Queue rows expose file size, detected version/codepage, current stage, and honest result class.
- `packaging/verify_release.py` gates the profile-only PyInstaller data manifest and executable-only Inno Setup input.
- Release script verifies generated PyInstaller executable and Inno Setup installer exist and are non-empty before reporting success.
- A 20-item `.r` batch test confirms independent report generation without changing original bytes.
- Text candidates are extracted without assuming one input codepage; each item keeps offset, byte interval, encoding, confidence, and `raw_hex`.
- Each inspection can emit `<stem>.p` as strict CP850 documentary output with observed procedure markers and text candidates; the nested result class is `partial-non-compilable`.
- CLI `--source-output` selects the documentary `.p` destination; the default is beside the JSON report.
- CLI `--conflict-policy fail|suffix` plans JSON and `.p` names as one output pair; existing files are not overwritten by inspection mode.

## Verification (2026-11-13)

- `PYTHONPATH=src QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -p "test_*.py" -v`: `Ran 613 tests in 153.238s`; `OK (skipped=10)`. Raw log: `C:\Users\daniel_trajano\Documents\progress-r-evidence\phase1-homologation-20261113\tests-reproducibility-round2-final.log`, SHA-256 `ef1cb160e420ed81908e3f2c88a7062ff015d749c1820a1774f74b0b6306d2d3`.
- The GUI smoke tests pass, including 7-tab verification, documentary code view, and binary differential view.
- `python -m compileall -q src tests packaging`: exit 0. `git diff --check`: exit 0.
- `packaging\build_release.ps1 -Iscc "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"`: exit 0; PyInstaller 6.13.0, Inno Setup 6.5.4; `verify_release.py` passed both artifacts. Raw log: `C:\Users\daniel_trajano\Documents\progress-r-evidence\phase1-homologation-20261113\build-release.log`, SHA-256 `8f1a3ec32477fd5c18d95a21777a791618052c56e69bc292a24c4960910ad759`.
  - `dist\progress-r-inspector.exe`: 45,942,277 bytes, SHA-256 `a85e9e50bd9834e804a76bd58e14edc02b499ece76eef2d19886ced7d5c81176`.
  - `installer-output\progress-r-inspector-setup.exe`: 47,836,151 bytes, SHA-256 `1737d1005b147f69e41912389cbaaf21621aeb60dfea4c0f3b9f495003aa7bdf`.
  - Build not byte-reproducible; hashes identify exact artifacts.
- Packaged executable `--self-test` host exit 0, synthetic input, `status=pass`, `result_class=metadata`, `source_encoding=cp850`; log and output retained in evidence directory.
- Release outputs use ignored `dist/`, `build/`, and `installer-output/` paths; installer source includes only the built executable.
- `build_release.ps1` now syntax-checks every packaging PowerShell script before packaging.

## Clean-Windows Homologation (Windows Sandbox)

`packaging\sandbox\Invoke-Homologation.ps1` starts a fresh Windows Sandbox with the `wsb` CLI
(networking disabled; clipboard, audio, video and printer redirection disabled), maps only the
installer, `homologate.ps1` and a synthetic `sample.r` read-only (never `referencias/`), runs
`homologate.ps1` as the sandbox user, validates `homologation.json` with
`packaging\homologation_report.py`, and always stops the VM in a `finally` block.

Prior result (2026-11-09) applies only to prior installer SHA `8b3e7dc62b18d0b7517a71930b628069899a49f77c52577fdbad36e386dd0b11`; historical evidence only.

### Historical 2026-11-09 run

| Step | Result |
|---|---|
| install (`/VERYSILENT`, per-user, no admin) | pass, exit 0 |
| installed executable present | pass, 45,539,070 bytes |
| `--self-test` from the installed executable | pass, exit 0, result class `metadata`, CP850 |
| GUI launch | pass, process alive after 5 s |
| uninstall (`/VERYSILENT`) | pass, exit 0 |
| application directory removed | pass |

- Environment: Windows 11 Enterprise build 26100 Sandbox image, user `WDAGUtilityAccount`, no Python on `PATH`.
- Durable copy outside git: `%USERPROFILE%\Documents\progress-r-evidence\phase1-homologation-20261109\`; `homologation.json` SHA-256 `7401f57b611c203d6981b635f79dc2cf407b046eea8c1ae12e6d45b3c5232ff9`.
- `%APPDATA%\ProgressRInspector\config.json` is created by the first launch and intentionally survives uninstall (user data).
- Two earlier runs produced no report. Cause found and fixed: on Windows PowerShell 5.1, `ConvertTo-Json` throws `Argument types do not match` for `@($List)`, so `homologate.ps1` died before writing the report and before shutting the VM down. The script now serializes `$Steps.ToArray()`, bounds every child process with a timeout, logs each step, and writes the report from a `finally` block.
- The Sandbox image is a Windows 11 Enterprise base, so this is one clean-Windows data point, not a matrix of Windows versions.

### Current installer — 2026-11-13

Installer SHA-256 `1737d1005b147f69e41912389cbaaf21621aeb60dfea4c0f3b9f495003aa7bdf`; validator exit 0, `status=pass`. `homologation.json` SHA-256 `a6a0d4fe6e04022835036196e833c0cb2beb4acb5bec65cd2c25f0064ca8d152`.

| Step | Result |
|---|---|
| Install (`/VERYSILENT`, per-user) | Pass, installer exit 0 |
| Installed EXE present | Pass, 45,942,277 bytes |
| Synthetic `.r` self-test | Pass, exit 0, `metadata`, CP850 |
| GUI launch | Pass, process alive after 5 s |
| Uninstall (`/VERYSILENT`) | Pass, exit 0 |
| Application directory removed | Pass; user config intentionally remains |

Environment: Windows 11 Enterprise build 26100 Sandbox, `WDAGUtilityAccount`, Python absent from PATH, networking disabled. Only current installer, homologation script and synthetic `.r` staged; no `referencias/` used. Host log `sandbox-homologation-retry.log`, SHA-256 `6ef5054b3ddec33d3b7cfdb5081f3987ee59dc820af19cb9ec8e0338da067135`. Sandbox stopped by script; `wsb.exe list --raw` empty.

## Requirement Coverage (PRD Section 6, P0)

Test ids are `module.Class.test_name` under `tests/`. Rows marked **new** were added in
`stage/1-mvp-desktop-closeout` to close a gap found while mapping.

| RF | Acceptance criterion | Covering tests | Gap |
|---|---|---|---|
| RF-01 | Add/remove files, folder, drag and drop; list shows path, size, status; invalid entries ignored with a clear message | `test_models.*test_input_collection_is_recursive_unique_and_diagnostic`, `*test_non_recursive_collection_does_not_enter_subdirectories`; `test_input_model.*test_model_deduplicates_and_updates_status`; **new** `test_phase1_acceptance.*test_rf01_queue_shows_path_size_and_status`, `*test_rf01_remove_and_clear_buttons_update_the_queue`, `*test_rf01_invalid_entries_are_ignored_with_a_clear_message`, `*test_rf01_drop_adds_files_and_folders_recursively`, `*test_rf01_drag_accepts_urls_and_rejects_other_data` | none |
| RF-02 | Static inspection without executing R-code; SHA-256, header hex, strings, references with offsets | `test_r_code.*test_inspection_emits_hash_header_and_does_not_assume_text_encoding`, `*test_string_extraction_preserves_byte_offsets_and_honors_limit`, `*test_hex_dump_is_bounded_and_preserves_offsets`, `*test_matador_report_contains_bounded_binary_evidence` | none |
| RF-03 | Version/family and codepage detector returns value plus evidence, or `desconhecido` | `test_detector.*test_verified_profile_requires_exact_signature`, `*test_ambiguous_profiles_stay_unknown`, `*test_unclassified_header_stays_unknown_with_observed_evidence`, `test_compiler_profile.*test_reports_propagate_the_observed_signature` | header profile `12.2` emitted with evidence; no universal version/codepage coverage |
| RF-04 | Recover identifiable procedures; `matador.r` yields its 12 names; numeric types stay uninterpreted | `test_procedure_records.*test_matador_has_twelve_records_and_nineteen_parameters`, `test_corpus.*test_matador_has_twelve_structural_procedure_names`, `test_procedure_records.*test_malformed_field_is_preserved_and_not_inferred` | structural extraction only, not body recovery |
| RF-05 | Batch mode with per-file progress, independent results, failure diagnostics | `test_inspection_service.*test_batch_keeps_invalid_item_failure_local_and_emits_progress`, `*test_cancelled_batch_returns_cancelled_item`, `*test_twenty_inputs_complete_without_modifying_originals`; **new** `test_phase1_acceptance.*test_rf05_failed_item_is_local_and_logged_without_hiding_successes` | cancellation is checked between phases, not inside one read |
| RF-06 | Export with `encoding='cp850'`, no silent replacement | `test_encoding.*test_writer_preserves_cp850_bytes`, `*test_writer_reports_unrepresentable_character`, `test_reconstruction.*test_documentary_source_escapes_unrepresentable_display_and_keeps_raw_hex`, `test_phase1_acceptance.*test_rf06_emitted_source_keeps_accented_characters_as_cp850_bytes`, `*test_documentary_source_defaults_to_crlf_line_endings`, `*test_documentary_source_uses_lf_when_configured` | CP850 and configured CRLF/LF covered; unrepresentable characters rejected/reported |
| RF-07 | Provenance: offsets, rule/parser, confidence | `test_report.*test_report_keeps_metadata_claim_and_provenance`, `test_reconstruction.*test_documentary_source_preserves_text_bytes_and_procedure_metadata`, `test_detector.*test_unclassified_header_stays_unknown_with_observed_evidence` | none |
| RF-08 | Honest output: no unproven ABL; undecidable parts flagged | `test_inspection_service.*test_inspection_writes_metadata_report_and_cp850_source_output`, `test_reconstruction.*test_documentary_source_preserves_text_bytes_and_procedure_metadata` (`partial-non-compilable`), `test_gui_smoke.*test_window_accepts_r_code_and_exposes_metadata_only_actions` (disclaimer in the Código `.p` tab) | none |
| RF-16 | `%APPDATA%\ProgressRInspector\config.json`, `C:\` default output, changes survive restart, internal corpus not exposed | `test_config.*test_defaults_use_windows_root_without_internal_corpus_path`, `*test_config_round_trip_persists_user_paths_and_policy`, `*test_missing_config_is_created_with_defaults`, `*test_legacy_reference_path_is_ignored`, `test_gui_smoke.*test_window_persists_runtime_configuration`; **new** `test_phase1_acceptance.*test_rf16_settings_survive_a_restart` | none |

## Headless Self-Test

`progress-r-inspector.exe --self-test INPUT.r OUTPUT_DIR` (`progress_decompiler.selftest`)
runs the normal inspection service without importing Qt, never executes the R-code, and
verifies the emitted JSON report and strict-CP850 `.p`. The windowed executable has no
console, so the verdict is also written to `OUTPUT_DIR/self-test.json`; the exit code is
`0` pass, `2` failure, `64` usage. Existing outputs are never overwritten.

## MVP Acceptance Coverage (PRD Section 11)

| Criterion | Current evidence | Status / limit |
|---|---|---|
| Recursive `referencias/` inventory; `.r` binaries, `.p`/`.w` sources, pairs/orphans/ambiguities | `test_corpus.*` recursive inventory and classification tests; `test_corpus.*test_matador_source_oracle_confirms_all_r_code_markers` | Covered in repo corpus; originals read-only; matching never proves source reconstruction |
| `matador.r`, 12 procedure names | `test_procedure_records.*test_matador_has_twelve_records_and_nineteen_parameters`; `test_corpus.*test_matador_has_twelve_structural_procedure_names` | Covered; structural names only |
| SHA-256, offsets, possible codepages, recognized structures | `test_r_code.*test_inspection_emits_hash_header_and_does_not_assume_text_encoding`; offset/string/hexdump tests; `test_compiler_profile.*test_reports_propagate_the_observed_signature` | Covered; 12.2 is observed header signature, not universal file-version/codepage detector |
| 20 consecutive inputs, originals unchanged, isolated failures | `test_inspection_service.*test_twenty_inputs_complete_without_modifying_originals`; `test_phase1_acceptance.*test_rf05_failed_item_is_local_and_logged_without_hiding_successes` | Covered by automated test |
| Reproducible reports; strings never labeled compilable | `test_phase1_acceptance.OutputAcceptanceTests.test_mvp_reports_are_reproducible` (`tests/test_phase1_acceptance.py`); `test_report.*test_report_keeps_metadata_claim_and_provenance`; `test_reconstruction.*test_documentary_source_preserves_text_bytes_and_procedure_metadata` | `referencias/matador.r` inspected in two independent CLI Python processes, `PYTHONHASHSEED=1`/`2`, distinct output dirs; both reports confirm 12 procedures. JSON bytes/parsed values and `.p` bytes/SHA-256 compared exactly. No fields normalized: output destination not serialized; input path identical. |
| Automated emitted CP850 bytes and accented characters | `test_phase1_acceptance.*test_rf06_emitted_source_keeps_accented_characters_as_cp850_bytes`; `test_encoding.*test_writer_reports_unrepresentable_character` | Covered; strict rejection/reporting |
| Windows `.exe` starts | Fresh build + `--self-test` exit 0 on host; current Sandbox installed EXE launched | Pass; one Windows 11 image |
| Inno Setup installer on clean Windows; only allowed runtime files | `verify_release.py` allowlist pass; current installer Sandbox install/self-test/GUI/uninstall/removal; validator pass | Pass for current artifact; one Windows image only |

## Gate Decision

Official condition: PRD §12 Fase 1 requires tests RF-01..RF-08 and RF-16 complete. PRD §11 additionally requires clean-Windows installation of current Inno Setup artifact with permitted files only and reproducible reports. `test_mvp_reports_are_reproducible` compares two complete inspections; build, allowlist check, host self-test and current-installer Sandbox install/self-test/GUI/uninstall/removal passed. **Gate Fase 1 atendido — auditoria supervisor: APROVADO COM RESSALVAS (2026-11-13).**

Evidence directory: `C:\Users\daniel_trajano\Documents\progress-r-evidence\phase1-homologation-20261113\`. Master manifest `phase1-evidence-manifest.json` records raw-log hashes, command/environment/cwd, timing/exit data and SHA-256 of altered repository files. Current homologation JSON SHA-256 above. Historical homologation JSON SHA-256 `7401f57b611c203d6981b635f79dc2cf407b046eea8c1ae12e6d45b3c5232ff9` belongs to prior installer only.

Retry succeeded after raising shell timeout to 1,200,000 ms; prior 120 s timeout was wrapper limit, not Sandbox script timeout. Run ID `85335491-7ee8-42cc-98c5-8f2c6d990ed5`. No `referencias/` input used. Supervisor ressalvas: Windows 11 Sandbox only, no Windows 10; EXE/installer unsigned; no clean-machine CI; cancellation only between phases; codepage may remain unknown; reproducibility test skips if corpus fixture absent; PyInstaller missing-module list covers optional imports, not proof that every runtime path is exercised.

Functional decompilation general gate remains **not met**. Product remains structural inspector / partial reconstructor; supported decoder subset does not establish general decompilation.

## Known Gaps

- No universal R-code family/input-codepage detector exists; exact compiler-header signature test identifies supported header as `12.2`, unknown/ambiguous profiles remain unknown.
- Top-level result class remains `metadata`; generated `.p` is documentary and `partial-non-compilable`, not functional ABL reconstruction.
- Text extraction is heuristic and may produce possible candidates from binary-looking byte runs; raw bytes and confidence must be reviewed.
- Cancellation is checked between service phases; large single-file reads are not interruptible.
- UI details include bounded hexdump; full-file and interactive offset navigation remain future work.
- Line endings configurable and persisted (`AppConfig.line_ending`); CRLF default and LF option covered by tests.
- Homologation covers one Windows 11 Sandbox image and the per-user installer; there is no CI-based clean-machine run and no Windows 10 data point.
- The executable and installer are unsigned.
- Opt-in suite `PROGRESS_R_TEST_POWERSHELL=1` not run in this session; known host flakiness retained (8/13 runs with PowerShell subprocess failed temp cleanup vs 0/22 without; mechanism unknown). Release build syntax-checks packaging PowerShell scripts.
- Instruction-frame evidence remains inconclusive; Phase 2 reconstruction gate remains closed.
