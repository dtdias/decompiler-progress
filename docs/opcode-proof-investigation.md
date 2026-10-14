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

## Focused Follow-up

A second bounded scan followed two raw 32-bit levels: R-code literal address -> stored pointer -> executable occurrence. The scan produced no pointer-chain candidates for `rlOpcode` or `opCode = ...`. It did produce 15 direct candidates for `RCODEMGT.SEG`; the first candidate at `0x0086880c` disassembled as `PUSH 0x00c8cef8`, `PUSH 2`, `CALL 0x004743c0`, stack cleanup, and `RET`. This is a short native reporting path around an R-code-related error string, not an identified dispatcher. Pointer-scan evidence was written outside the repository with SHA-256 `40164d819239b58319c33011929b8ca4e8a0c0c2f66165ba0331ebff16976f27`.

The separate `prodbg.dll` target was analyzed fully by local Ghidra in 18 seconds. It recovered `pddetCheckDebug` at `0x10002170`, size `685`, plus debugger JNI exports and PVM/debug strings. Provider-derived native pseudocode for that function includes `getenv("RDLGUBED")` and construction of `ProDCTConversationWithPVM%s`; no R-code/opcode literal or R-code dispatch was observed. The pseudocode is native decompiler output, not original source or runtime evidence. The exported evidence was written outside the repository with SHA-256 `47f3188371fb7ba6951e6dfc065780afa0d033a10166b0804ffebf10e0ee5d90`.

The focused REA function request for `pddetCheckDebug` still returned `MCP error -32001: Request timed out`. Local Ghidra therefore supplies the bounded native observation; REA coverage remains unavailable for this function.

Current decision: `prodbg.dll` is evidenced as a debugger/PVM bridge candidate, not as an R-code opcode source. Continue opcode work against `_progres.exe`; do not broaden the gate with debugger strings or native pseudocode.

## Next Probe

Use the saved partial Ghidra project to inspect only `_progres.exe` code/data candidates that can be independently tied to R-code processing. Preserve provider identity, timeout coverage, raw bytes, and limitations. Do not search the whole procedure or string inventory repeatedly, and do not promote inferred pseudocode to R-code semantics.
