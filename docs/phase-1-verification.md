# Phase 1 Verification

## Scope

Phase 1 adds a PySide6 desktop shell around the existing metadata-only inspector.
It does not add opcode decoding, procedure-body recovery, IR, or source reconstruction.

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

## Verification

- `PYTHONPATH=src python -m unittest discover -s tests -v`: 112 tests passed.
- `QT_QPA_PLATFORM=offscreen`: model, worker, and window smoke tests passed (including 7-tab verification, honest code disclaimer, and binary differential view).
- `python -m compileall -q src tests packaging`: passed.
- `python -m PyInstaller --noconfirm --clean --distpath <temp> --workpath <temp> packaging\progress_r_inspector.spec`: passed with PyInstaller 6.13.0.
- Built Windows executable started successfully for an eight-second smoke run, created the default user config, and was then terminated by the test harness.
- `powershell.exe -ExecutionPolicy Bypass -File packaging\build_release.ps1`: passed with PyInstaller 6.13.0 and Inno Setup 6.5.4; both generated artifacts passed non-empty checks.
- `git diff --check`: passed.
- Release outputs use ignored `dist/`, `build/`, and `installer-output/` paths; installer source includes only the built executable.

## Known Gaps

- No verified R-code family or input codepage detector exists; `unknown` is intentional.
- Result class remains `metadata`; no `.p` is generated from current evidence.
- Cancellation is checked between service phases; large single-file reads are not interruptible.
- UI details include bounded hexdump; full-file and interactive offset navigation remain future work.
- Packaging was smoke-tested on the current Windows host, not on a clean Windows image.
- The installer was compiled but not executed; clean-machine installation remains a release-environment check.
- Instruction-frame evidence remains inconclusive; Phase 2 reconstruction gate remains closed.
