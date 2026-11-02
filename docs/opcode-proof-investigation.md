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
- `rlOpcode` begins at `0x00db7e28`; the substring match `opcode` starts at `0x00db7e2a`.
- The `opCode` format string begins at `0x00dbfc8c`; the substring match `opcode` starts at `0x00dbfca9`.
- `procedure`, `EXECUTE`, `VIRTUAL-*`, and other runtime/API strings.

The bounded 32-bit scan found executable references to generic `EXECUTE` and `PROCEDURE` strings. The first corrected scan also found direct raw references to the two opcode-related literals, but the references land inside immediate operands rather than at instruction starts. A targeted disassembly at `0x004daf64` produced native x86 instructions (`PUSH`, `CALL`, `ADD`, `JMP`) associated with the `EXECUTE` string; it did not identify an R-code dispatcher or instruction boundary.

These are static string/reference observations only. They do not identify an R-code opcode, operand binding, procedure body, or version profile. The opcode-proof gate remains blocked.

## Focused Follow-up

A second bounded scan followed two raw 32-bit levels: R-code literal address -> stored pointer -> executable occurrence. The scan produced no pointer-chain candidates for `rlOpcode` or `opCode = ...`. It did produce 15 direct candidates for `RCODEMGT.SEG`; the first candidate at `0x0086880c` disassembled as `PUSH 0x00c8cef8`, `PUSH 2`, `CALL 0x004743c0`, stack cleanup, and `RET`. This is a short native reporting path around an R-code-related error string, not an identified dispatcher. Pointer-scan evidence was written outside the repository with SHA-256 `40164d819239b58319c33011929b8ca4e8a0c0c2f66165ba0331ebff16976f27`.

The exporter was then tightened to retain Ghidra instruction text and accept a bounded linear instruction count. A 64-instruction observation beginning at `0x00868820` shows 16-bit fields at `[ESI+0x3a]` and `[ESI+0x36]` used with `index << 5` and `[EBP+0x79c]`; `[ESI+0x38]` is also loaded and checked against `0xffff` in the same path. The path pushes record fields and `RCODEMGT.SEG` to `0x004743c0` with selector values `2` and `3`. A separate bounded entry at `0x00868b30` performs allocation/copy operations, uses fixed IDs such as `0xd36`, `0xd37`, `0xd5e`, and `0xd64`, and calls through the import slot `[0x00c539d0]`. These are native table/segment-management observations; they do not establish record semantics, an instruction boundary, an opcode, or an operand binding.

The shared callee observation at `0x004743c0` begins with a `0x408`-byte stack frame, global/context checks, calls to `0x00472410` and `0x004737e0`, and a return. It receives `RCODEMGT.SEG` from the caller, but the bounded entry does not expose an opcode dispatch. The new evidence files are outside the repository: `progres-native-evidence-rcode-seg-00868820-v3.json` (SHA-256 `9a96e57874b565a1aab22f38ace15145d9ef6f889ae027ef4e58b1274476a572`), `progres-native-evidence-helper-004743c0-v1.json` (SHA-256 `ca46ef304dc868fe5e39379449817346ecf2795d91247e51b556aac2ce13023c`), and `progres-native-evidence-rcode-seg-00868a08-v1.json` (SHA-256 `e98cabcc46748de6e271db691aab2c9f54964570255829f63bbf9d38199010ce`).

The earlier interpretation of `0x00c539d0` as an internal dispatch/data table is invalidated by a PE import-directory audit. `0x00c539d0` is the IAT slot for `strncpy` from `api-ms-win-crt-string-l1-1-0.dll`; adjacent slots include `strncmp` at `0x00c539d4` and `_strdup` at `0x00c539d8`. The raw on-disk IAT word `0x009878c2` is an import-table value, not evidence that `0x009878c2` is the call target. Therefore `progres-native-evidence-calltable-009878c2-v1.json` is retained as bytes observed at an IAT value, but its prior dispatch interpretation is withdrawn. A bounded observation of `0x00a714f0`, one of the segment-path callees, still shows wrapper/allocation-like control flow with ID checks for `2` and `3`, calls to `0x00a701c0` and `0x00a7ac40`, and no observed R-code opcode literal or dispatch. Evidence files are outside the repository: `progres-native-evidence-iat-c539d0-v1.json` (SHA-256 `306bda5d587e3c69fdd3946663a6ae354f8af9d6490dc4529677693afb71a0e5`), `progres-native-evidence-calltable-009878c2-v1.json` (SHA-256 `858fd9144b81dc9f3b66ad3bce940c4988d3931f4c8560ec6656a7ca2064030b`), and `progres-native-evidence-alloc-00a714f0-v1.json` (SHA-256 `414bd9f08d101b06d023f45539046e4f8f896e5b1cd742a2c3bfe3d01cd48c76`).

The separate `prodbg.dll` target was analyzed fully by local Ghidra in 18 seconds. It recovered `pddetCheckDebug` at `0x10002170`, size `685`, plus debugger JNI exports and PVM/debug strings. Provider-derived native pseudocode for that function includes `getenv("RDLGUBED")` and construction of `ProDCTConversationWithPVM%s`; no R-code/opcode literal or R-code dispatch was observed. The pseudocode is native decompiler output, not original source or runtime evidence. The exported evidence was written outside the repository with SHA-256 `47f3188371fb7ba6951e6dfc065780afa0d033a10166b0804ffebf10e0ee5d90`.

The focused REA function request for `pddetCheckDebug` still returned `MCP error -32001: Request timed out`. Local Ghidra therefore supplies the bounded native observation; REA coverage remains unavailable for this function.

Current decision: `prodbg.dll` is evidenced as a debugger/PVM bridge candidate, not as an R-code opcode source. Continue opcode work against `_progres.exe`; do not broaden the gate with debugger strings or native pseudocode.

## Next Probe

No further R-code claim is warranted from this path. Preserve `0x00c539d0` as an import-slot observation, not as an unresolved internal table. Future opcode work should return to controlled `.r` differentials or a separately identified interpreter path, not broaden this native helper chain.

## REA Retry

On 2026-10-27, REA reopened the same SHA-pinned `_progres.exe` through Ghidra `12.1.4` without launching it. A named-procedure regex search for `opcode`, `dispatch`, `interpreter`, and `execute` timed out. Typed references to `rlOpcode` at `0x00db7e2a`, a 32-byte read at that address, a 32-byte read of the IAT slot `0x00c539d0`, and single-instruction inspection at `0x00868820` also each timed out with `MCP error -32001`. The session was closed. This retry adds a provider-availability limitation only; it supplies no dispatcher, byte, instruction, opcode, or operand evidence.

## Corrected Native Address and Opcode-Like Probe

On 2026-10-28, the local Ghidra exporter was corrected to preserve VA, RVA, Ghidra block offset, PE file offset, and the containing instruction for raw literal matches. Fresh no-analysis projects were used so prior speculative disassembly could not contaminate instruction boundaries. The exporter completed successfully without launching `_progres.exe`.

- `rlOpcode` begins at VA `0x00db7e28`, RVA `0x009b7e28`, file offset `10181160`. The raw reference at `0x009ca9f8` is the immediate operand of `PUSH 0xdb7e28` at `0x009ca9f7`; the path calls `0x0097f4f0` and `0x00a130f0`, then performs record-field checks. It does not expose an R-code dispatcher.
- The `opCode` format string begins at VA `0x00dbfc8c`, RVA `0x009bfc8c`, file offset `10213516`. The raw reference at `0x00a132d5` is the immediate operand of `PUSH 0xdbfc8c` at `0x00a132d4`, followed by `CALL 0x0044a180`.
- A bounded path beginning at `0x00a130f0` shows the format/logging sequence, then reads a byte from `[ESI+0x1]`, bounds-checks it against `0x64`, maps it through `[0x00a14204]`, and performs `JMP dword ptr [EAX*4 + 0x00a14154]` at `0x00a1333b`.
- Adjacent static literals include `adbkey`, `updctr`, `blk`, `ofst`, `SCH_S`, `SCH_X`, `JTA`, and `PROG`. This is consistent with a native database/transaction-record or log-record dispatch candidate, not proof of an R-code interpreter. The classification is static and inferred; runtime meaning remains unobserved.
- The fresh evidence files are outside the repository: `progres-native-evidence-corrected-rcode-start-fresh.json` (SHA-256 `b1ecac4516bb99f7b2c3b513c80dcfe7511699ebf8250db8bd94baf32c21104a`), `progres-native-evidence-corrected-opcode-start-fresh.json` (SHA-256 `9d9a94a3245b2ff2661e91892163c4d2baced83886873f6e91badea1e0bab0eb`), and `progres-native-evidence-opcode-path.json` (SHA-256 `95a098a438ebcc2cb882a50980d155fdd0a2212dc9cd88cd3963a70815df89ab`).

These observations identify an opcode-like native record path but do not identify an R-code opcode, operand binding, procedure body, or functional reconstruction rule. The opcode-proof gate remains blocked.

## Authorized ASSIGN Matrix Retry

On 2026-10-27, the authorized OpenEdge `12.2` compiler ran the fixed ASSIGN instruction-frame matrix in isolated temporary directories. The report is outside the repository at `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-20261027\report.json`, 1,382,848 bytes, SHA-256 `6d7f5316f8a508bc4a24266b95e2920ed9ec447deb4973beb8b4d2814803a9bc`.

The matrix scheduled and accepted all 200 observations across normal and `MIN-SIZE` modes. Three first attempts returned `runtime_failed` and were accepted on isolated retries; they remain recorded as infrastructure failures. Candidate frames for procedure and operand axes survived both modes, but presence, order, and target axes did not survive identically. Declaration and procedure-name controls also failed mode survival, and at least one candidate overlapped a source-metadata control signature. The report declares `opcode: not_identified` and `procedure_body_recovery: not_identified`. This result remains insufficient for decoder, IR, or reconstructed ABL claims.

## ASSIGN Frame V3 Source Controls

On 2026-10-27, the authorized OpenEdge `12.2` compiler ran a V3 fixed-inventory ASSIGN matrix with two additional diagnostic controls: a source-comment change and leading-whitespace change. The report is outside the repository at `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-v3-20261027\report.json`, 1,653,694 bytes, SHA-256 `49c39eea8b3af4d8eafabf68752135b5aa240ce9a0dc37fd8445527b966eb262`.

All 240 observations were accepted: 12 derivation cases, normal and `MIN-SIZE` modes, two batches, and five repeats. Every comparison had full intra-mode cross-pair support. Procedure and operand candidates again survived identically across modes. Presence, order, and target candidates remained only partial across modes. Declaration, procedure-name, comment, and whitespace controls were each mode-dependent; source-control changes therefore still cannot be excluded from candidate frame bytes. The report remains `inconclusive`, declares `opcode: not_identified`, and blocks rule freeze, holdouts, decoder, IR, and reconstructed ABL claims.

## Frozen ASSIGN Operand Holdout

On 2026-10-27, the operand-reference candidate profile derived from the authorized ASSIGN matrix was frozen before any holdout compilation. The frozen rule is outside the repository at `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-operand-freeze-20261027\rule.json`, SHA-256 `a689f07e0c664d133ed16c3bde9695f4962461c39a3b64445dbd1772af0293cb`. Two sealed holdout sources were then compiled in five batches with two repeats each, producing 20 accepted observations.

The holdout report is outside the repository at `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-operand-holdout-results-20261027\report.json`, 84,355 bytes, SHA-256 `def7b46dd567434bae2a0a14efc7a843d1d99d84236764a97e33dcce9a9674e2`. It records matching toolchain profile and source hashes, and all 20 predictions matched the frozen `literal_operand_reference` and `target_operand_reference` fields. This supports only a profile-scoped candidate operand-reference mapping. The report explicitly does not claim literal-pool boundaries, instruction boundaries, opcode decoding, procedure-body recovery, or functional decompilation. The opcode-proof gate remains blocked.

## ASSIGN Frame V4 Trailing Controls

On 2026-10-28, the authorized OpenEdge `12.2` compiler ran a V4 fixed-inventory ASSIGN matrix with two controls appended after both procedure bodies: a trailing comment and trailing whitespace. These controls distinguish source-metadata effects from a simple source-prefix/body-offset shift. The report is outside the repository at `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-v4-20261028\report.json`, 1,877,380 bytes, SHA-256 `e6fdbdd19923853831eb8eebbd6ee29e9427b7a2d7afe9b7e05c5ce9c130dda5`.

All 280 observations were accepted: 14 derivation cases, normal and `MIN-SIZE` modes, two batches, and five repeats. Both trailing controls produced anchored candidate spans in both modes, but their signatures survived only partially across modes. This shows source metadata can alter the R-code beyond a mere prefix shift, so it does not isolate an instruction frame. Procedure and operand candidates again survived; presence, order, and target did not. The report remains `inconclusive`, declares `opcode: not_identified`, and blocks rule freeze, holdouts, decoder, IR, and reconstructed ABL claims.

## Segment-Aware ASSIGN Retention

On 2026-10-28, the authorized synthetic ASSIGN matrix was rerun with durable raw-artifact retention and segment-local audit evidence. The run used only generated CP850 sources and compilation; no `.r` output was executed.

- Report: `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-segmented-20261028-v2\report.json`; SHA-256 `5807280225d6b87646755cf990747dafb2e17ab61be74fe4b6c42f3259bbcabb`.
- All 280 slots were accepted. The output retained 280 `.r` files and 280 listing sidecars under `raw-artifacts/`, each linked from the report by relative path, size, and SHA-256.
- Normal mode produced 140 verified segment maps from the fixed segment table. Segment-local comparisons used only matching verified range identities.
- The then-current parser produced no verified fixed segment table for `MIN-SIZE` in 140 observations. Heuristic directory records were rejected rather than promoted to segment evidence.
- Segment-local evidence narrows storage regions but does not identify an opcode or operand binding. The report remains `inconclusive`, declares `opcode: not_identified`, and leaves the gate blocked.

## Compact MIN-SIZE Segment Table

On 2026-10-28, the retained artifacts were rechecked against a compact structural table present in `MIN-SIZE` output. The table has text and debug ranges, a zero init range, a bounded directory count, and complete directory entries. It is admitted only when all bounds, contiguity, marker, and directory invariants hold; `PROC` markers remain inadmissible as a substitute.

- Parser rule: `compact_min_size_segment_header_v1`.
- All 140 normal and 140 `MIN-SIZE` artifacts parsed with `status: observed`.
- All 140 `MIN-SIZE` tables occurred at offset `112`; all normal tables used `fixed_segment_header_v1`.
- All 12 segment-local comparisons in each mode had matching verified segment identities.
- Updated report: `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-segmented-20261028-v3\report.json`; 5,849,788 bytes; SHA-256 `8b6f0d7707659ec571b5481838631eba78f7f16e288371082ee11e9d0527842d`.
- All 280 observations and retained artifacts remain complete. The report still declares `opcode: not_identified`; segment boundaries do not establish opcode or operand semantics.

## Segment Parser Revalidation

On 2026-11-02, the same authorized OpenEdge `12.2` matrix was rerun after tightening compact-table admission. Compact tables now require the marker, a complete bounded directory, unique IDs, directory entries after the table, and non-overlapping directory/fixed ranges. Legacy fixed-table fixtures remain supported without requiring the optional marker.

- Report: `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-segmented-20261102-v4-report.json`; 5,856,745 bytes; SHA-256 `ffc58a8e6fa5f989f1cd46660271c43ee65f1a6821ae595e3b905a5041271a31`.
- All 280 scheduled slots and observations were accepted; two transient attempts were retried and retained as failed-attempt metadata.
- Segment evidence was observed for all 280 outputs: 140 `fixed_segment_header_v1` and 140 `compact_min_size_segment_header_v1`.
- The report remains `inconclusive` with `opcode: not_identified`; no decoder, IR, or reconstructed ABL claim is promoted.
