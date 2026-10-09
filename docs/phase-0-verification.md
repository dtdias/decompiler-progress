# Phase 0 Verification

## Verified

- `PYTHONPATH=src python -m unittest discover -s tests -v` covers corpus pairing, marker extraction, source-oracle coverage, CP850 output, and reports.
- `python -m progress_decompiler.cli` reports 12 structural procedure names from `referencias/matador.r`.
- `matador.w` independently declares the same 12 procedure names; it validates marker coverage only and is never used as reconstruction input.
- Current corpus has 12 exact-stem pairs: 122 source declarations, 114 R-code markers, and 104 confirmed names.
- CP850 writer round-trips accented ABL text and rejects unrepresentable characters with position data.
- `.vscode/launch.json` exposes `F5: Phase 0 Tests` for the same unittest suite.

## Known Gaps

- Inspector recognizes only `NUL + PROC` procedure-name markers; it does not decode procedure bodies, operands, or control flow.
- Corpus coverage gaps are evidence for further format research, not missing source copied into output.
- Source/R-code pairing uses exact relative stems only; metadata-based pairing remains unimplemented.
- Source encoding is reported as `unknown` until a validated detector exists.
- No OpenEdge compilation validation, desktop UI, batch worker, or executable packaging exists.
- Result class remains `metadata`; this phase is not functional decompilation.
