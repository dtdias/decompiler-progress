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

## Local Ghidra Probe

On 2026-10-14, Ghidra `12.1.4` headless analysis was run locally against the same SHA-pinned executable without launching it. A bounded run used `-analysisTimeoutPerFile 180`; analysis timed out after 180 seconds, but the post-script completed and the import was saved. No matching native function was recovered for the selected terms.

The no-analysis exporter then performed bounded raw scans over initialized memory and executable blocks. Evidence JSON was written outside the repository at `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\progres-native-evidence-raw-xrefs.json`, SHA-256 `4b819b95ddc28f868b38ef6682792bdf143468d02e89e891f6f3dfac74eebe93`.

Observed literal contexts include:

- `-cprcodein`, `-cprcodeout`, `OO4GL.Rcode`, `RcodeMgt.Segments`, `RCODE-INFORMATION`, and `Bad RCODE`.
- `rlOpcode` at `0x00db7e2a` and `opCode = %s%s%s` at `0x00dbfca9`.
- `procedure`, `EXECUTE`, `VIRTUAL-*`, and other runtime/API strings.

The bounded 32-bit scan found executable references to generic `EXECUTE` and `PROCEDURE` strings, but no direct reference to the `rlOpcode` or `opCode = ...` literals. A targeted disassembly at `0x004daf64` produced native x86 instructions (`PUSH`, `CALL`, `ADD`, `JMP`) associated with the `EXECUTE` string; it did not identify an R-code dispatcher or instruction boundary.

These are static string/reference observations only. They do not identify an R-code opcode, operand binding, procedure body, or version profile. The opcode-proof gate remains blocked.

## Next Probe

Use the saved partial Ghidra project to inspect only candidate code/data references that can be independently tied to R-code processing. Preserve provider identity, timeout coverage, raw bytes, and limitations. Do not search the whole procedure or string inventory repeatedly, and do not promote inferred pseudocode to R-code semantics.
