# Phase 1 Verification

## Scope

Phase 1 adds a PySide6 desktop shell around the existing metadata-only inspector.
It does not add opcode decoding, procedure-body recovery, IR, or source reconstruction.

## Implemented

- `.r` file and recursive-folder collection with duplicate and invalid-input diagnostics.
- Read-only batch service with per-item results, progress callbacks, cancellation state, and report conflict policy.
- Corpus inspection cache for one service batch.
- Conservative family/version/codepage detector returning `unknown` when no verified rule exists.
- PySide6 queue, drag/drop, metadata tabs, logs, progress, cancel, output selection, and report export.
- CP850 writer remains strict; metadata-only inspections never emit `.p` source.
- Python module entrypoint: `python -m progress_decompiler`.
- Desktop console entrypoint: `progress-r-desktop`.
- PyInstaller spec at `packaging/progress_r_inspector.spec`.

## Verification

- `PYTHONPATH=src python -m unittest discover -s tests -v`: 70 tests passed.
- `QT_QPA_PLATFORM=offscreen`: model, worker, and window smoke tests passed.
- `python -m compileall -q src tests packaging`: passed.
- `python -m PyInstaller --noconfirm --clean --distpath <temp> --workpath <temp> packaging\progress_r_inspector.spec`: passed with PyInstaller 6.13.0.
- Built Windows executable started successfully for a two-second smoke run and was then terminated by the test harness.
- `git diff --check`: passed.

## Known Gaps

- No verified R-code family or input codepage detector exists; `unknown` is intentional.
- Result class remains `metadata`; no `.p` is generated from current evidence.
- Cancellation is checked between service phases; large single-file reads are not interruptible.
- UI currently shows metadata, symbols, references, and errors; advanced hexdump/diff views remain future work.
- Packaging was smoke-tested on the current Windows host, not on a clean Windows image.
- Instruction-frame evidence remains inconclusive; Phase 2 reconstruction gate remains closed.
