# Phase 0 Verification

## Verified

- `PYTHONPATH=src python -m unittest discover -s tests -v` passes 6 tests on Python 3.13.3.
- `python -m progress_decompiler.cli` reports 12 structural procedure names from `referencias/matador.r`.
- CP850 writer round-trips accented ABL text and rejects unrepresentable characters with position data.
- `.vscode/launch.json` exposes `F5: Phase 0 Tests` for the same unittest suite.

## Known Gaps

- Inspector recognizes only `NUL + PROC` procedure-name markers; it does not decode procedure bodies, operands, or control flow.
- Source/R-code pairing uses exact relative stems only; metadata-based pairing remains unimplemented.
- Source encoding is reported as `unknown` until a validated detector exists.
- No OpenEdge compilation validation, desktop UI, batch worker, or executable packaging exists.
- Result class remains `metadata`; this phase is not functional decompilation.
