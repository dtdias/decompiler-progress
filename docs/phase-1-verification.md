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

## Verification

- `PYTHONPATH=src QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v`: 275 tests passed (1 opt-in PowerShell parse test skipped by default). Five consecutive full runs were clean.
- The GUI smoke tests pass, including 7-tab verification, documentary code view, and binary differential view.
- `python -m compileall -q src tests packaging`: passed.
- `git diff --check`: passed.
- `packaging\build_release.ps1` (Python 3.13.3, PyInstaller 6.13.0, Inno Setup 6 `ISCC`): built the release and passed `verify_release.py` for the executable and installer.
  - `dist\progress-r-inspector.exe`: 45,539,070 bytes, SHA-256 `39aa54d48ae17abd4c1bca6584694f823b9d64d07b5e72d8bc970e4ff66f4d4e`.
  - `installer-output\progress-r-inspector-setup.exe`: 47,428,547 bytes, SHA-256 `8b3e7dc62b18d0b7517a71930b628069899a49f77c52577fdbad36e386dd0b11`.
  - The build is not byte-reproducible, so a rebuild changes these hashes; the evidence below is tied to this installer.
- The packaged executable passed `--self-test` on the build host (exit 0, `metadata`, CP850).
- Release outputs use ignored `dist/`, `build/`, and `installer-output/` paths; installer source includes only the built executable.
- `build_release.ps1` now syntax-checks every packaging PowerShell script before packaging.

## Clean-Windows Homologation (Windows Sandbox)

`packaging\sandbox\Invoke-Homologation.ps1` starts a fresh Windows Sandbox with the `wsb` CLI
(networking disabled; clipboard, audio, video and printer redirection disabled), maps only the
installer, `homologate.ps1` and a synthetic `sample.r` read-only (never `referencias/`), runs
`homologate.ps1` as the sandbox user, validates `homologation.json` with
`packaging\homologation_report.py`, and always stops the VM in a `finally` block.

Result for the installer above (validator exit 0, status `pass`):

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

## Requirement Coverage (PRD Section 6, P0)

Test ids are `module.Class.test_name` under `tests/`. Rows marked **new** were added in
`stage/1-mvp-desktop-closeout` to close a gap found while mapping.

| RF | Acceptance criterion | Covering tests | Gap |
|---|---|---|---|
| RF-01 | Add/remove files, folder, drag and drop; list shows path, size, status; invalid entries ignored with a clear message | `test_models.*test_input_collection_is_recursive_unique_and_diagnostic`, `*test_non_recursive_collection_does_not_enter_subdirectories`; `test_input_model.*test_model_deduplicates_and_updates_status`; **new** `test_phase1_acceptance.*test_rf01_queue_shows_path_size_and_status`, `*test_rf01_remove_and_clear_buttons_update_the_queue`, `*test_rf01_invalid_entries_are_ignored_with_a_clear_message`, `*test_rf01_drop_adds_files_and_folders_recursively`, `*test_rf01_drag_accepts_urls_and_rejects_other_data` | none |
| RF-02 | Static inspection without executing R-code; SHA-256, header hex, strings, references with offsets | `test_r_code.*test_inspection_emits_hash_header_and_does_not_assume_text_encoding`, `*test_string_extraction_preserves_byte_offsets_and_honors_limit`, `*test_hex_dump_is_bounded_and_preserves_offsets`, `*test_matador_report_contains_bounded_binary_evidence` | none |
| RF-03 | Version/family and codepage detector returns value plus evidence, or `desconhecido` | `test_detector.*test_verified_profile_requires_exact_signature`, `*test_ambiguous_profiles_stay_unknown`, `*test_unclassified_header_stays_unknown_with_observed_evidence` | no verified profile exists, so output is `unknown` by design |
| RF-04 | Recover identifiable procedures; `matador.r` yields its 12 names; numeric types stay uninterpreted | `test_procedure_records.*test_matador_has_twelve_records_and_nineteen_parameters`, `test_corpus.*test_matador_has_twelve_structural_procedure_names`, `test_procedure_records.*test_malformed_field_is_preserved_and_not_inferred` | structural extraction only, not body recovery |
| RF-05 | Batch mode with per-file progress, independent results, failure diagnostics | `test_inspection_service.*test_batch_keeps_invalid_item_failure_local_and_emits_progress`, `*test_cancelled_batch_returns_cancelled_item`, `*test_twenty_inputs_complete_without_modifying_originals`; **new** `test_phase1_acceptance.*test_rf05_failed_item_is_local_and_logged_without_hiding_successes` | cancellation is checked between phases, not inside one read |
| RF-06 | Export with `encoding='cp850'`, no silent replacement | `test_encoding.*test_writer_preserves_cp850_bytes`, `*test_writer_reports_unrepresentable_character`, `test_reconstruction.*test_documentary_source_escapes_unrepresentable_display_and_keeps_raw_hex`; **new** `test_phase1_acceptance.*test_rf06_emitted_source_keeps_accented_characters_as_cp850_bytes` | emitted `.p` uses LF; the PRD's preferred, configurable CRLF is not implemented |
| RF-07 | Provenance: offsets, rule/parser, confidence | `test_report.*test_report_keeps_metadata_claim_and_provenance`, `test_reconstruction.*test_documentary_source_preserves_text_bytes_and_procedure_metadata`, `test_detector.*test_unclassified_header_stays_unknown_with_observed_evidence` | none |
| RF-08 | Honest output: no unproven ABL; undecidable parts flagged | `test_inspection_service.*test_inspection_writes_metadata_report_and_cp850_source_output`, `test_reconstruction.*test_documentary_source_preserves_text_bytes_and_procedure_metadata` (`partial-non-compilable`), `test_gui_smoke.*test_window_accepts_r_code_and_exposes_metadata_only_actions` (disclaimer in the Código `.p` tab) | none |
| RF-16 | `%APPDATA%\ProgressRInspector\config.json`, `C:\` default output, changes survive restart, internal corpus not exposed | `test_config.*test_defaults_use_windows_root_without_internal_corpus_path`, `*test_config_round_trip_persists_user_paths_and_policy`, `*test_missing_config_is_created_with_defaults`, `*test_legacy_reference_path_is_ignored`, `test_gui_smoke.*test_window_persists_runtime_configuration`; **new** `test_phase1_acceptance.*test_rf16_settings_survive_a_restart` | none |

## Headless Self-Test

`progress-r-inspector.exe --self-test INPUT.r OUTPUT_DIR` (`progress_decompiler.selftest`)
runs the normal inspection service without importing Qt, never executes the R-code, and
verifies the emitted JSON report and strict-CP850 `.p`. The windowed executable has no
console, so the verdict is also written to `OUTPUT_DIR/self-test.json`; the exit code is
`0` pass, `2` failure, `64` usage. Existing outputs are never overwritten.

## Known Gaps

- No verified R-code family or input codepage detector exists; `unknown` is intentional.
- Top-level result class remains `metadata`; generated `.p` is documentary and `partial-non-compilable`, not functional ABL reconstruction.
- Text extraction is heuristic and may produce possible candidates from binary-looking byte runs; raw bytes and confidence must be reviewed.
- Cancellation is checked between service phases; large single-file reads are not interruptible.
- UI details include bounded hexdump; full-file and interactive offset navigation remain future work.
- The emitted `.p` uses LF line endings; the PRD's preferred, configurable CRLF option is not implemented.
- Homologation covers one Windows 11 Sandbox image and the per-user installer; there is no CI-based clean-machine run and no Windows 10 data point.
- The executable and installer are unsigned.
- Spawning `powershell` from the unit suite made unrelated tests' temp cleanups flaky on this host (8 of 13 measured full-suite runs failed with it, 0 of 22 without it). The mechanism was not identified; the parse test is opt-in (`PROGRESS_R_TEST_POWERSHELL=1`) and `build_release.ps1` performs the same check.
- Instruction-frame evidence remains inconclusive; Phase 2 reconstruction gate remains closed.
