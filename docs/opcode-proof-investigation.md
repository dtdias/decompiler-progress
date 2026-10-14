# Opcode Proof Investigation

## Gate

No decoder, IR, or reconstructed ABL instruction is permitted until one controlled R-code shape has a reproducible opcode/operand mapping and an independent holdout validates it. Storage/reference correlation alone is insufficient.

## Static Target

- Path: `C:\Progress\DLC122\bin\_progres.exe`
- SHA-256: `96c98a49120c7b9c943f754f88f5e60353f088c5a9d977147d58bd5c324e7277`
- Format: PE executable
- Architecture reported by REA: x86
- Method: local, read-only REA static admission; no executable launch.

## Result

REA admitted the target, but the following literal procedure/string searches each returned `MCP error -32001: Request timed out`:

- Procedure names: `rcode`, `opcode`, `pcode`
- Strings: `R-code`

No native procedure, instruction, call edge, dispatcher, opcode table, operand binding, or R-code format fact was returned. Therefore this investigation establishes only the target identity and a tooling limit; it provides no evidence for a decoder rule.

## Next Probe

After a responsive REA/Ghidra session is available, use the narrowest available operation on one already evidenced candidate address, then preserve provider identity, coverage, references, and limitations. Do not search the whole procedure or string inventory repeatedly, and do not promote inferred pseudocode to R-code semantics.
