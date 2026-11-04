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

- `PYTHONPATH=src python -m unittest discover -s tests -v`: 233 tests passed in the current rerun.
- The GUI smoke tests pass, including 7-tab verification, documentary code view, and binary differential view.
- `python -m compileall -q src tests packaging`: passed.
- `python -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging\progress_r_inspector.spec`: passed with PyInstaller 6.13.0.
- `dist\progress-r-inspector.exe` passed `verify_release.py`, started for a five-second smoke run, and was then terminated by the test harness.
- A previous `build_release.ps1` run passed with PyInstaller 6.13.0 and Inno Setup 6.5.4; Inno Setup is unavailable on the current host, so it was not regenerated in the latest rerun.
- `git diff --check`: passed.
- Release outputs use ignored `dist/`, `build/`, and `installer-output/` paths; installer source includes only the built executable.

## Known Gaps

- No verified R-code family or input codepage detector exists; `unknown` is intentional.
- Top-level result class remains `metadata`; generated `.p` is documentary and `partial-non-compilable`, not functional ABL reconstruction.
- Text extraction is heuristic and may produce possible candidates from binary-looking byte runs; raw bytes and confidence must be reviewed.
- Cancellation is checked between service phases; large single-file reads are not interruptible.
- UI details include bounded hexdump; full-file and interactive offset navigation remain future work.
- Packaging was smoke-tested on the current Windows host, not on a clean Windows image.
- The installer was compiled but not executed; clean-machine installation remains a release-environment check.
- Instruction-frame evidence remains inconclusive; Phase 2 reconstruction gate remains closed.
