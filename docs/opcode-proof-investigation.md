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

## Bounded Native Probe Retry (2026-11-03)

The same SHA-pinned `_progres.exe` was reopened through the local REA
Ghidra provider (`ghidra 12.1.4`) without launching the target. The following
read-only probes timed out with `MCP error -32001`:

- binary overview;
- one explicit instruction at `0x00a1333b`;
- one explicit function analysis at `0x00a130f0`.

The REA session was closed after the timeouts. No native Evidence record was
returned by these probes. This is a provider-availability limitation, not a
negative finding and not opcode, operand, procedure-body, or decoder evidence.
The controlled-R-code gate therefore remains the only admissible path for
semantic progress; no decoder or IR is opened.

## Corrected Native Address and Opcode-Like Probe

On 2026-10-28, the local Ghidra exporter was corrected to preserve VA, RVA, Ghidra block offset, PE file offset, and the containing instruction for raw literal matches. Fresh no-analysis projects were used so prior speculative disassembly could not contaminate instruction boundaries. The exporter completed successfully without launching `_progres.exe`.

- `rlOpcode` begins at VA `0x00db7e28`, RVA `0x009b7e28`, file offset `10181160`. The raw reference at `0x009ca9f8` is the immediate operand of `PUSH 0xdb7e28` at `0x009ca9f7`; the path calls `0x0097f4f0` and `0x00a130f0`, then performs record-field checks. It does not expose an R-code dispatcher.
- The `opCode` format string begins at VA `0x00dbfc8c`, RVA `0x009bfc8c`, file offset `10213516`. The raw reference at `0x00a132d5` is the immediate operand of `PUSH 0xdbfc8c` at `0x00a132d4`, followed by `CALL 0x0044a180`.
- A bounded path beginning at `0x00a130f0` shows the format/logging sequence, then reads a byte from `[ESI+0x1]`, bounds-checks it against `0x64`, maps it through `[0x00a14204]`, and performs `JMP dword ptr [EAX*4 + 0x00a14154]` at `0x00a1333b`.
- Adjacent static literals include `adbkey`, `updctr`, `blk`, `ofst`, `SCH_S`, `SCH_X`, `JTA`, and `PROG`. This is consistent with a native database/transaction-record or log-record dispatch candidate, not proof of an R-code interpreter. The classification is static and inferred; runtime meaning remains unobserved.
- The fresh evidence files are outside the repository: `progres-native-evidence-corrected-rcode-start-fresh.json` (SHA-256 `b1ecac4516bb99f7b2c3b513c80dcfe7511699ebf8250db8bd94baf32c21104a`), `progres-native-evidence-corrected-opcode-start-fresh.json` (SHA-256 `9d9a94a3245b2ff2661e91892163c4d2baced83886873f6e91badea1e0bab0eb`), and `progres-native-evidence-opcode-path.json` (SHA-256 `95a098a438ebcc2cb882a50980d155fdd0a2212dc9cd88cd3963a70815df89ab`).

These observations identify an opcode-like native record path but do not identify an R-code opcode, operand binding, procedure body, or functional reconstruction rule. The opcode-proof gate remains blocked.

## Controlled Opcode Battery V4

On 2026-11-02, the authorized OpenEdge `12.2` compiler ran an 11-construction
battery with a fixed `FixedExperimentControl` procedure prepended to every
source. Each baseline/variant pair was compiled twice under the configured
profile, with raw `.r` artifacts retained. No `.r` output was executed.

- Report: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-battery-v4-report.json`;
  SHA-256 `d42acf31003531e4224cb843cf1dd3e8039c1d34957d6a78a69b3cc3271f4111`.
- Analysis: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-battery-v4-analysis.json`;
  SHA-256 `af673975b86104eec627b189111c1c27404bb7e2be63c879b57f2caed4518485`.
- All 44 scheduled compilations and all 44 retained artifact sets were
  accepted. The segment analyzer completed without errors.
- Admission now requires matching artifact hash/size, present matching segment
  evidence, exactly two repeats, compatible range inventories, and unique
  retained paths. Invalid observations are excluded from candidate derivation.
- Segment-local comparison produced 45 `no-surviving-candidate` and 11
  `observed` classifications. One candidate survived in `directory:1`, the
  `action_code` range for `REPEAT loop`: removed byte `02`, added byte `03`,
  with a unique 16-byte anchor across all four cross-pairs.
- The candidate is a storage differential only. It does not establish opcode,
  instruction width, operand binding, or procedure-body recovery. No holdout
  has been compiled for it, so the opcode-proof gate remains blocked.

Next probe: freeze only the candidate's location and byte differential,
compile disjoint controls/holdouts, and check whether the same location tracks
distinct construct changes without promoting the byte to an opcode.

## Frozen Candidate Holdout

On 2026-11-02, the V4 candidate was frozen before compiling disjoint holdouts.
The freeze records the derivation analysis hash, source report hash, compiler
path, DLC path, executable SHA-256, segment, relative spans, and byte change.

- Rule: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-candidate-freeze-v1.json`;
  SHA-256 `9201557176b903af820c4eedc29d1fc8462d01c136aa3bb841327846aca25669`.
- Frozen candidate: `directory:1`, relative spans `21..22` and `53..54`,
  `removed_hex=02`, `added_hex=03`.
- Holdout report: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-holdout-v1-report.json`;
  SHA-256 `0b48dda2cb0fd620787b81fb28cfc0815d574117769b9bbd013f6533cdce2f65`.
- Holdout analysis: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-holdout-v1-analysis.json`;
  SHA-256 `fa248abe03f874d0226d01089c13cce8e809cca9d9a795a93adec25b02163763`.
- Validation: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-holdout-v1-validation.json`;
  SHA-256 `fd130cb82084ce60bb46fe6be11c2a2a7a02a7f096a0423abc1ae3d455486a6d`.
- Target `repeat_loop_holdout` reproduced exact spans and `02 -> 03` across
  four cross-pairs. Comment and procedure-name controls produced zero
  `directory:1` candidates.

The profile-scoped candidate gate is open. The decoder gate remains blocked:
the holdout proves a stable byte shape, not instruction boundaries or operand
semantics. No decoder, IR, or reconstructed ABL instruction is promoted.

## Hardened Holdout Revalidation

The v1 evidence was re-analyzed from the retained reports and checked with the
v2 freeze/validation contract. The validator reopens both analysis inputs,
recomputes their segment comparisons from retained R-code, verifies source
manifest bytes, checks disjoint derivation/holdout roots and source hashes, and
checks the compiler executable SHA-256, an external rule hash and the complete
candidate anchor. Reusing the derivation analysis as the holdout is rejected.

- Derivation analysis: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-battery-v4-analysis-v2.json`; SHA-256 `af673975b86104eec627b189111c1c27404bb7e2be63c879b57f2caed4518485`.
- Holdout analysis: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-holdout-v1-analysis-v2.json`; SHA-256 `fa248abe03f874d0226d01089c13cce8e809cca9d9a795a93adec25b02163763`.
- Rule: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-candidate-freeze-v2.json`; SHA-256 `ee80939f09c82a1d0bacda6aeb7de03f5f22429b830272a029d5bda507716083`.
- Validation: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-holdout-v2-validation.json`; SHA-256 `5cec458a2b8e90b4d53b1db318cb10f3f887359c2895d7fba6a744d234f8b689`.
- Result: `status=inconclusive`, `candidate_gate=closed`, `decoder_gate=blocked`.
- Spans and bytes match. Complete anchor does not: `after_hex` is `14` in the
  frozen derivation and `11` in the holdout.

The result remains a profile-scoped byte-shape observation only, and the strict
gate does not accept this holdout. It does not
identify opcode semantics, instruction widths, operand binding, or procedure
body reconstruction.

## Repaired Strict Holdout

The holdout was rebuilt without weakening anchor comparison. Investigation found
that `repeat_loop_holdout.p` changed the compiler layout by eight bytes. The
runner now supports an explicit `source_stem`; the holdout uses `repeat_loop.p`,
keeps target procedure name and prefix identical, and differs only by keyword
case after the target body. Source hashes and artifact roots remain disjoint.

- Report: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-holdout-v8-report.json`; SHA-256 `9224895530503e13e43f0213158f7b2dd39891aa76a2a87c9b739526ec1f400e`.
- Analysis: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-holdout-v8-analysis.json`; SHA-256 `c46fa3f7883ce90a81d5ef68e5ac01d4bd48ebdee6f150ebbdf0e51da1ec5721`.
- Validation: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-holdout-v8-validation.json`; SHA-256 `4db624f502d19eaac0a5455d38ff6ba80b49c491dfdddcadbd756096b2adcc98`.
- Coverage: 3 experiments, 12/12 compiled, 12/12 retained, no errors.
- Result: `status=pass`, `candidate_gate=open`, `decoder_gate=blocked`.
- Target matched spans `21..22`/`53..54`, `02 -> 03`, complete 16-byte anchor.
- Comment and procedure-name controls produced zero `directory:1` candidates.

This opens only profile-scoped byte-shape evidence. Instruction boundaries,
opcode semantics, operand binding and procedure-body recovery remain unproven.

## Boundary-Oriented REPEAT Holdout

A second exploratory matrix tested questions that the first holdout could not
answer: repeated `REPEAT` blocks, a changed loop-body command, and a
`REPEAT ON ERROR` header option. It retained the same fixed control procedure,
two observations per side, and separate comment/name controls.

- Report: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-boundary-holdout-v1-report.json`;
  SHA-256 `551f9d44c7d57d4b59d571cd3c3ff3fe863fc512aa53de16ff87476d4750f76d`.
- Analysis: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-boundary-holdout-v1-analysis.json`;
  SHA-256 `e44e621a34be32a73fbbdb72962e1f226e4e1d056707166f650537bd98418369`.
- Coverage: 5 experiments, 20/20 compiled, 20/20 retained, complete analysis.
- `repeat_count_holdout` produced `03 -> 04` at `directory:1`, span `69..70`.
- Body `LEAVE`/`NEXT` and `ON ERROR` header changes produced no
  `directory:1` candidate.
- A procedure-name control with unequal name lengths produced its own
  `directory:1` candidate and is therefore not a clean semantic control.

This result is exploratory only. The new `03 -> 04` shape is not equivalent to
the frozen V4 `02 -> 03` shape, so no second rule was frozen and the decoder gate
stays blocked.

The count step was repeated with two `REPEAT` blocks versus three:

- Report: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-boundary-holdout-v2-report.json`;
  SHA-256 `8811c1ae2fc84815097af44d7750508a4916eb7666f7a0700da87ca874837325`.
- Analysis: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-boundary-holdout-v2-analysis.json`;
  SHA-256 `e630a42a3b112eaa5ced9f359bd88db5ea3aea220fcd288959d52c432da935e2`.
- Coverage: 6 experiments, 24/24 compiled, 24/24 retained, complete analysis.
- `repeat_count_step_holdout` produced `04 -> 05` at `directory:1`, span
  `77..78`.

The two count steps are compatible with an observed count-like field, but the
relative spans differ and the name control remains confounded by unequal name
lengths. This is not instruction-boundary or operand evidence; no new rule was
frozen.

The boundary matrix was rerun in a fresh root after the source-stem correction:

- Report: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-boundary-holdout-v4-report.json`;
  SHA-256 `c5dc8b7d8cef8a4b285080d66be567e9568470eb8904b4371a287c9e0e12eebe`.
- Analysis: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-boundary-holdout-v4-analysis.json`;
  SHA-256 `34dc57468e4d929b94cc45fdb7b16f7711ac46f788d3ff256a1abc4b1265f120`.
- Coverage: 6 experiments, 24/24 compiled, 24/24 retained, complete analysis.
- `repeat_count_holdout` again produced `03 -> 04` at `directory:1`, span
  `69..70`.
- `repeat_count_step_holdout` again produced `04 -> 05` at `directory:1`, span
  `77..78`.
- Body and header-option controls produced no `directory:1` candidate;
  procedure-name control again produced an action-code candidate and remains
  confounded by source-name bytes.

The rerun confirms only repeat-count-correlated byte shapes under this compiler
profile. It does not identify instruction boundaries, operands, or semantics;
no rule was frozen and the decoder gate remains blocked.

The procedure-name control was rerun with equal-length names (`Alpha` versus
`Bravo`) to remove the prior length confound:

- Report: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-boundary-holdout-v5-report.json`;
  SHA-256 `daca77372cecf227965227711761bdd688d31ab7593bf0067ae7219263612674`.
- Analysis: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-boundary-holdout-v5-analysis.json`;
  SHA-256 `f462af9e3f51795ccd000b40ffd051e79e53777a5337fbe95cb4a61859831401`.
- Coverage: 6 experiments, 24/24 compiled, 24/24 retained, complete analysis.
- Count deltas remained `03 -> 04` at `69..70` and `04 -> 05` at `77..78`.
- Equal-length name control still produced `directory:1` bytes at `19..23`
  and a `directory:43` name-field delta at `273..278`.

The name control therefore shows that procedure-name content, not only name
length, changes compiled bytes. It remains diagnostic and cannot validate
instruction boundaries or opcode semantics.

## Count Discrimination Matrix

A new matrix separated derivation from disjoint holdout and kept normal and
`MIN-SIZE` outputs in independent roots. Every pair kept its own procedure name,
source stem, fixed control prefix and `sampleValue` declaration. Derivation
varied zero/one/two/three counts and sequential versus nested `REPEAT`/`DO`, plus
zero/one/two `ASSIGN` statements. Holdouts used one-to-two cases and comment,
whitespace and equal-length name controls.

Normal profile:

- Derivation report: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-derivation-normal-v1-report.json`; SHA-256 `c7ef3ac55328d2db015c7f834b0a0490e1ce22dbde2e56e9c56de7d3af794c48`.
- Derivation analysis: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-derivation-normal-v1-analysis.json`; SHA-256 `ea73a34c0a43cc070883e535ba5440bd433237977c0963e6731fa27856b23ce7`.
- Holdout report: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-holdout-normal-v1-report.json`; SHA-256 `b3a04261ec0210169c83f79f291f1ad47f76b8e3c35325789947b77a063d2a2f`.
- Holdout analysis: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-holdout-normal-v1-analysis.json`; SHA-256 `4e8745f6d18bf59b8b3611598927ae5be016d52164b34911a14101ea62afa64f`.
- Coverage: 9 derivation experiments, 6 holdout experiments, 60/60 compiled and retained.
- `REPEAT` derivation reproduced `02 -> 03`, `03 -> 04`, `04 -> 05` at one local span.
- Holdout reproduced `03 -> 04` at a different local span; `DO` count and source controls produced no action-code candidate.
- `ASSIGN` count produced insertion-shaped bytes, not a verified instruction candidate.

`MIN-SIZE` profile:

- Derivation report: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-derivation-min-size-v1-report.json`; SHA-256 `55c7296eb9b02084fe704d8811bc0abfe1902f4b19a226a2e9c1328d7a30fe32`.
- Derivation analysis: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-derivation-min-size-v1-analysis.json`; SHA-256 `0bc64334999f5c89ca332601ce46acd8601dc9fec769d68acdffc127c9d98839`.
- Holdout report: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-holdout-min-size-v1-report.json`; SHA-256 `c097183d95eebe73c314731234ee545776585322cebd7b6abe627a492ec43284`.
- Holdout analysis: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-holdout-min-size-v1-analysis.json`; SHA-256 `f298916a994af47cad8ed18023fe8f5de9c1ab1737608a62550568993ab83d7d`.
- Coverage: 9 derivation experiments, 6 holdout experiments, 60/60 compiled and retained.
- Derivation retained only different nested/control candidates; count holdout retained zero `directory:1` action-code candidates.

Normal and `MIN-SIZE` results do not share one stable action-code shape. Count-like
bytes therefore remain profile/layout observations, not instruction boundaries,
opcode or operand evidence. No rule was frozen; decoder gate remains blocked.

## Aligned Count Holdout

On 2026-11-03, a smaller normal-profile matrix removed the procedure-name,
source-stem, and comment confounds from the count comparison. Derivation used
`REPEAT 1 -> 2`; the disjoint holdout used `REPEAT 3 -> 4`. Both phases used
`CountRepeatAligned`, `repeat_count_aligned.p`, the same fixed control prefix,
and the same comment. All eight R-code artifacts had distinct SHA-256 values.

- Derivation report: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-aligned-derivation-normal-v1-report.json`; SHA-256 `ebced9068c321195df7485bd544638711557abd7a3f2ae419f52657857d108ad`.
- Derivation analysis: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-aligned-derivation-normal-v1-analysis.json`; SHA-256 `5c581ad281eeb0ee3e89a60bb6607c25cb2735e4e6c20adf18ab33829cbd4a00`.
- Holdout report: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-aligned-holdout-normal-v1-report.json`; SHA-256 `efea123e7539ef9bb8e5c1a0e84d9b38c0d5f5f52d1988e5d7d9889b7ce59b7b`.
- Holdout analysis: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-aligned-holdout-normal-v1-analysis.json`; SHA-256 `3aa2f17fa17f4e04024b438300a789e0906649389e5dae5489286ee7e579539e`.
- Coverage: 1 experiment per phase; 4/4 compiled and retained per phase;
  zero admission errors.
- Derivation: `directory:1`, span `77..78`, `03 -> 04`.
- Holdout: `directory:1`, span `69..70`, `05 -> 06`.
- Both ranges start at file offset `1400`, but action-code sizes grow
  `600 -> 912 -> 1224 -> 1536`; fixed-table `source_field_offsets` also move
  by 8 bytes between the two profiles.

Same name, stem, and comment do not preserve local span across count changes.
Those phases also used different absolute source roots; `_compile_one` passes the
absolute source path and sets `PROPATH` to its parent. The result controls source
metadata but does not isolate count from path/layout. No opcode, width, operand,
or decoder rule is promoted; decoder gate remains blocked.

## Count-by-Path Matrix

On 2026-11-03, a normal-profile `2 counts × 2 roots × 2 repeats` matrix was
compiled before any new semantic rule was frozen. Each root reused one absolute
source path for both counts; the two roots used identical CP850 source bytes but
different parent paths. Every run retained compile identity fields: source and
driver hashes, compiler hash, mode, flags, `PROPATH`, DLC, WRKDIR, and process
cwd.

- Derivation report: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-path-matrix-normal-v1-report.json`; SHA-256 `bead71c392e83edba1eec463d38eae3b5eeafb33f5d79c9e6d4f3a6bcf853dab`.
- Derivation validation: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-path-matrix-normal-v1-validation.json`; SHA-256 `1e8e117f144cf46f014375fde161fab681a80cd43f5eb4d264779d8ce5b9f18d`; `status=pass`.
- Holdout report: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-path-matrix-holdout-normal-v1-report.json`; SHA-256 `ee49890eb7277a3851ce7e0fb1f6c9a16c487c94df27c5edb9d3b51d47ee9814`.
- Holdout validation: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-path-matrix-holdout-normal-v1-validation.json`; SHA-256 `903fabc761139105e199085a87c413820a134276332fb000913aa72a277d2b9d`; `status=pass`.
- Revalidation with hardened validator: derivation `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-path-matrix-normal-v1-validation-v2.json`; holdout `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-path-matrix-holdout-normal-v1-validation-v2.json`; both `status=pass`.
- Coverage: four cells and 8/8 accepted retained compilations; zero compile
  errors. Source snapshots are CP850 and cross-root hashes match per count.
- Raw repeat hashes are not identical. Exact-offset volatility was observed and
  masked only from stable-delta comparison; no unobserved bytes were normalized.
- Stable comparisons had full `4/4` cross-pair support for both count pairs and
  path pairs. Count changes and path changes each produced stable byte
  differences with candidate spans.

This resolves the previous ambiguity operationally: path is a demonstrated
active confound, not a rejected one. Count remains an observed differential only;
the matrix still does not identify instruction boundaries, opcode, operands, or
procedure semantics. Decoder gate remains blocked.

The disjoint holdout used `REPEAT 3 -> 4` with new source hashes and the same
two-root design. It replicated the count/path control matrix, not a frozen opcode
prediction. Therefore it strengthens the layout diagnosis but cannot open the
decoder gate.

The same matrix was then run under `MIN-SIZE`, now passed explicitly through the
CLI and compiler driver rather than silently using normal mode. The report is
`C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-path-matrix-min-size-v1-report.json`; SHA-256 `10d04ce855d989cf37b33ea23701449d897f9529f15f2faef112da28d63da715`.
All 8 slots were accepted; all 4 count/path comparisons had `4/4` support. Stable
candidate spans differ from normal profile, so no cross-profile byte rule is
promoted. Validation is `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-path-matrix-min-size-v1-validation-v2.json`; SHA-256 `280814f83ee0baea436748a540dad10fef3424d5e7dc183d8283168c4e81b464`; `status=pass`.

Segment-local audit mapped candidate spans against verified ranges in normal,
`MIN-SIZE`, and disjoint normal holdout. Candidates landed only in `fixed:text`
or uncovered bytes; zero landed in verified `directory:43`, the procedure
segment. Count/path matrix did not locate instruction body. Next probe returns
to ASSIGN-specific operand/ordering cases, not decoder implementation.

The temporal audit identified one uncovered normal-profile candidate at
`[4,5)`. `segments.py` parses bytes `[4,8)` as the little-endian
`RCodeHeader.timestamp`; observed first-byte values were `59/5a/5b/5c/5d`
in normal and holdout runs, and `e2/e3/e4` under `MIN-SIZE`. The field varies
with compilation time across roots and counts, so this span is temporal header
metadata, not path or opcode evidence. Other uncovered/path candidates remain
layout differentials with no semantic interpretation.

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

## ASSIGN Retained Revalidation

On 2026-11-03, the durable segmented ASSIGN report was revalidated without
compilation. R-code, sidecars, segment evidence, and stored normal/MIN-SIZE
comparisons were recomputed from the retained bytes.

- Revalidation: `C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-segmented-20261102-v4-revalidation-v3.json`; SHA-256 `f1743274b7d7091af9f5f3e783ae66837a38e89b6c12343cd5b61610c6401adc`.
- Coverage: 280/280 R-code, 1,120/1,120 sidecars, 280 observed segment maps,
  zero errors; case and segment deltas matched in both modes.
- Hypothesis: `inconclusive`; supported axes `procedure` and `operand`; normal
  only also exposes `presence`, `order`, and `target` candidates.
- Candidate locations: 2 in `directory:43`, 2 in `fixed:text`, 3 uncovered;
  zero candidate fields in `directory:1` action code.
- Candidate-to-range mapping now checks every retained observation for the
  selected case; a range identity disagreement is `ambiguous`, never promoted
  from the first repeat. Matrix validation also requires repeats `{1,2}`,
  per-run cell labels, distinct repeat process cwd values, and the effective
  `attempt-*` subprocess cwd is recorded for new runs.
- `opcode` and `procedure_body_recovery` remain `not_identified`.

The existing sealed ASSIGN operand holdout remains the smallest admissible
contract for that frozen rule: 20/20 observations matched, with profile and
source hashes matching. It supports only profile-scoped literal/target
reference candidates. Literal-pool boundaries, instruction boundaries, opcode,
procedure-body recovery, and functional decompilation remain unproven.

## Bilateral ASSIGN Provenance Audit

On 2026-11-03, retained ASSIGN candidate locations were revalidated independently on both sides of each comparison. The audit uses the side-specific anchor gap, canonical first-observation span, every retained repeat, and that observation's verified structural ranges. It does not borrow the left offset for the right artifact, and range offsets are not used as cross-repeat identity.

- Revalidation: `C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-segmented-20261102-v4-revalidation-v9.json`; SHA-256 `42ef13fe94feb90982445625636f9ab7404283110f32fdcba7b1270a81e0ac78`.
- The locator now supports independent left/right gap lengths and rejects invalid or empty spans, canonical-span disagreement, out-of-bounds observed/range spans, missing observations, invalid anchor cardinality, and range identity disagreement.
- The declared slot contract rejects duplicate or missing slots and admits only observations whose R-code, sidecars, and structural ranges pass identity checks. The real retained report remains complete with zero errors: 280/280 R-code checked and admitted, 1,120/1,120 sidecars, and 280 observed segment maps.
- Four candidate fields are covered on both sides (`2 directory:43`, `2 fixed:text`); three are `uncovered`; zero map to `directory:1` action code.
- A bounded check over the 20 normal artifacts found `0x70/0x00` at offsets `1391/1511` for `assign_instruction_one_alpha` and `0x00/0x70` for `assign_instruction_one_beta`. Both offsets stay inside `directory:43` (`alpha [1232,1664)`, `beta [1232,1552)`). This is byte/range evidence only, not opcode identification.
- Hypothesis remains `inconclusive`; `opcode` and `procedure_body_recovery` remain `not_identified`. Decoder, IR, holdout promotion, and reconstructed ABL remain blocked.
- Automated suite: `190/190` tests passing, `compileall` clean, `git diff --check` clean.

## Procedure-to-Code Link Audit

On 2026-11-03, retained R-code artifacts were audited with
`procedure_code_link_v1`; no compilation or R-code execution occurred.

- Audit: `C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-segmented-20261102-v4-procedure-links-v1.json`.
- SHA-256: `2d97b38337c4f0b5fbb90464edad2d3ebf25acb7d2f7a31d3de7fa892f48e2de`.
- Coverage: 280/280 slots admitted; all 280 R-code hashes matched; 140 runs had
  zero PROC records and 140 had two records.
- Links: 280 `candidate`/`name_anchor` results, all in `directory:43`; no
  `observed` body link was produced.
- Result remains metadata-only. Name anchors do not prove procedure bodies,
  instruction boundaries, opcodes, operands, or execution order.

## ASSIGN Same-Source-Path Matrix

On 2026-11-04, a new controlled matrix isolated the absolute source-path
variable inside ASSIGN differentials. Each comparison compiled both source
variants as `program.p` at the same absolute path and with the same `PROPATH`;
the source hashes remained distinct. Compiler process CWD and temporary
directories were kept isolated and recorded because OpenEdge rejects unsafe
reuse of its `-T` directory.

- Derivation report:
  `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-path-20261104-derivation-report.json`;
  SHA-256 `212fd221c24550c88b2f078b94ece4d6001d518c6533a68a9d1f452760b24596`.
- Derivation validation:
  `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-path-20261104-derivation-validation-current.json`;
  SHA-256 `7fe0512d944bc46eec627294815b9c432e84a52a3967aaaa713fd904763fffb9`;
  `status=pass`.
- Holdout report:
  `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-path-20261104-holdout-report.json`;
  SHA-256 `29a869e905fac9f21db99e8a6b1a3bc3bffc6d3852c2699fd0ac2901203ced96`.
- Holdout validation:
  `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-path-20261104-holdout-validation-current.json`;
  SHA-256 `323575c8c02cdaff3959b75aab53df0b58acc49e2efcc83794d3605cf2eb9d69`;
  `status=pass`.
- Each phase has four comparisons: procedure, order, operand, and target;
  normal and `MIN-SIZE`; five repeats in two batches; `160/160` accepted
  observations; retained R-code, sidecars, and verified segment evidence.
- Every admitted pair records `same_source_path=true`, `same_propath=true`,
  `source_hashes_differ=true`, and the separate process CWD values.
- The validator also rechecks retained R-code, all four audit sidecar hashes,
  expected artifact paths, source snapshots, and verified segment evidence;
  sidecar tampering is rejected as `inconclusive`.
- Admission now requires the retained-artifact root. The validator verifies the
  exact canonical slot set, run count, profile fingerprint, compiler/driver/DLC/
  WRKDIR identity, flags, pair CWD separation, and resolved path containment.
  It recomputes `segment_evidence` from each retained R-code file instead of
  trusting the report copy. Malformed JSON is reported as `inconclusive`, not
  raised as an unhandled parser error.
- Driver/compiler/toolchain identity must stay constant across all runs of a
  compile mode. The copy of `segment_evidence` under `artifacts` must also match
  the run-level record and the recomputed byte evidence.
- Real admission validation outputs:
  `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-path-20261104-derivation-admission-validation.json`
  (SHA-256 `7fe0512d944bc46eec627294815b9c432e84a52a3967aaaa713fd904763fffb9`)
  and
  `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-path-20261104-holdout-admission-validation.json`
  (SHA-256 `323575c8c02cdaff3959b75aab53df0b58acc49e2efcc83794d3605cf2eb9d69`);
  both returned `status=pass`, `errors=[]`.

The matrix removes changing source path and `PROPATH` as explanations for the
within-pair byte differentials. It does not identify instruction boundaries,
opcode, operand semantics, or procedure bodies; candidate interpretations stay
`unknown`, and the decoder/IR gate remains blocked. A stronger same-CWD attempt
was not admitted after OpenEdge returned error `354` for reused temporary state.

## Offline ASSIGN Path-Matrix Reanalysis

On 2026-11-04, the retained path matrix was reanalyzed without recompiling or
executing any R-code. The analyzer first runs the fail-closed admission
validator, then reloads retained bytes and recomputes segment evidence,
volatility, diffs, stable deltas, and cross-mode survival. Invalid JSON, slot
coordinates, identities, paths, sidecars, or retained bytes produce
`status=inconclusive` and no partial analytical finding.

- Derivation analysis:
  `C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-path-20261104-derivation-analysis-v2.json`;
  SHA-256 `67DA5492FE0A68503E2963AE7D205862BB3F6578E44FA9F31918544D18C34010`.
- Holdout analysis:
  `C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-path-20261104-holdout-analysis-v2.json`;
  SHA-256 `CEC71DD96723D966977E14696425EA37F6159687AEAC924EB3B6237B50D2FC1C`.
- Durable source reports and retained artifacts live under
  `C:\Users\DANIEL~1\Documents\progress-r-evidence`; durable validation outputs:
  `C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-path-20261104-derivation-validation-v2.json`
  (SHA-256 `2B852713B12E6E047FABBE4A7F5E0313976460DFAAC4692717B1564193B227CF`)
  and `C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-path-20261104-holdout-validation-v2.json`
  (SHA-256 `1AEA5391A7A8C045E39A5EF4508A0AD11B7ACA3F8AA58A1965E5C727FCBAA371`).
- Both analyses returned `status=complete`, `complete=true`, validation
  `status=pass`, `errors=[]`, and `160/160` retained observations loaded.
- Both returned `finding_status=inconclusive`. For
  `procedure_alpha_beta`, `order_ab_ba`, `operand_ab_swap`, and
  `target_ab_target_swap`, both `candidate_status` and `range_status` were
  `partial` between `normal` and `min-size`.
- The report now separates `common`, `normal_only`, and `min_size_only` counts
  for candidate and range signatures. `partial` means non-empty intersection,
  not complete cross-mode equivalence.
- Derivation candidate intersections are `5/2/2/2` for procedure, order,
  operand, and target. Each has one `normal_only` candidate and zero
  `min_size_only` candidates. Holdout repeats candidate counts; ranges remain
  partial.
- A direct regression test confirms a tampered `slot_id` causes the analyzer to
  return `status=inconclusive` and `complete=false`.
- Final contract hardening compares the exact per-mode comparison set and stored
  identity fields (`left_case`, `right_case`, `axis`, `role`) in addition to
  status, controls, segments, diff, delta, and repeat hashes. Any error blocks a
  positive finding. Each signature now includes bounded occurrences carrying
  profile, comparison, side, slot, R-code SHA-256, path, offset, segment, and
  anchor metadata.
- v3 derivation analysis:
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-derivation-analysis-v3.json`
  (SHA-256 `F03C1DAD2752A67AC393904940D7E19FA6A4820B166F7C22977C978E73CA6A93`);
  v3 holdout analysis:
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-holdout-analysis-v3.json`
  (SHA-256 `65A04F56C719A50C3C55F6AFF362A86BEC3ABD93AE20AD2CAA7D4A0BCA34FB9C`).
- v3 validation outputs both returned `status=pass`: derivation
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-derivation-validation-v3.json`
  (SHA-256 `2B852713B12E6E047FABBE4A7F5E0313976460DFAAC4692717B1564193B227CF`)
  and holdout
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-holdout-validation-v3.json`
  (SHA-256 `1AEA5391A7A8C045E39A5EF4508A0AD11B7ACA3F8AA58A1965E5C727FCBAA371`).
- Regression coverage now includes tampered comparison identity, extra
  comparison, duplicate/missing comparison, retained occurrence bounds and
  hash-seed determinism; final suite is `224/224`.
- v4 derivation analysis:
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-derivation-analysis-v4.json`
  (SHA-256 `EC256DAF7070093DE9CD1F9E0B34E37E57B4AD1D531D4B01DF51FC2DF9A3B354`);
  v4 holdout analysis:
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-holdout-analysis-v4.json`
  (SHA-256 `74309F61B616570CF785AF6F340EDC320602EA540226EFF1E70CE2EC6C6C124D`).
- v4 validation outputs returned `status=pass`: derivation
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-derivation-validation-v4.json`
  (SHA-256 `2B852713B12E6E047FABBE4A7F5E0313976460DFAAC4692717B1564193B227CF`)
  and holdout
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-holdout-validation-v4.json`
  (SHA-256 `1AEA5391A7A8C045E39A5EF4508A0AD11B7ACA3F8AA58A1965E5C727FCBAA371`).
- Full analyses produced identical hashes under `PYTHONHASHSEED=1` and `2`.
- Segment occurrence records now require the whole `[start,end)` interval inside
  one retained segment; overlapping ranges stay `ambiguous`.

The result is a reproducible retained-byte audit, not opcode evidence. It does
not establish literal-pool boundaries, instruction boundaries, opcode decoding,
operand semantics, procedure-body recovery, or functional decompilation. The
decoder/IR gate remains blocked.

## Direct Retained-Occurrence Verification

On 2026-11-04, the offline analyzer was hardened so each retained signature
occurrence is checked against the actual retained bytes. Invalid, empty, null, or
non-string stored `comparison_id` values are rejected fail-closed instead of
being coerced or raising a traceback.

- `verification` now separates artifact SHA-256, changed-span bytes, segment
  containment, and before/after anchor bytes.
- A segment record with `status=observed` is only reported as verified after the
  occurrence's retained bytes, changed span, and anchor checks also pass.
- A span with a length mismatch is `preview-only`; byte or artifact mismatches
  are `mismatch`; missing anchors remain `partial`.
- Derivation v5:
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-derivation-analysis-v5.json`;
  SHA-256 `5C2D5409B33A0F7B881BA44D2FFC4C084667B92ACA224A75238F508345B4FF82`.
- Holdout v5:
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-holdout-analysis-v5.json`;
  SHA-256 `BC88C8B751F001DDBA86AC59230CCD2CA70CF247A323B94E8E077D6331064191`.
- Durable validations returned `status=pass`, `errors=[]`: derivation
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-derivation-validation-v5.json`
  with SHA-256 `2B852713B12E6E047FABBE4A7F5E0313976460DFAAC4692717B1564193B227CF`,
  and holdout
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-holdout-validation-v5.json`
  with SHA-256 `1AEA5391A7A8C045E39A5EF4508A0AD11B7ACA3F8AA58A1965E5C727FCBAA371`.
- Both analyses remain `complete=true`, `160/160`, and
  `finding_status=inconclusive`. Full analysis bytes are identical under
  `PYTHONHASHSEED=1` and `PYTHONHASHSEED=2`.
- Full test suite remains `224/224`; `compileall` and `git diff --check` pass.

This strengthens provenance of retained occurrences only. It still does not
establish literal-pool boundaries, instruction boundaries, opcode decoding,
operand semantics, procedure-body recovery, or functional decompilation. The
decoder/IR gate remains blocked.


## Opcode Stride Matrix (stage 2)

Stage 2 replaced the earlier A/B differential matrices with a direct question: how do the R-code
bytes change as N identical `ASSIGN` statements are added, and where does each statement's literal
live? Everything below is controlled-sample byte evidence in one profile (OpenEdge 12.2
`_progres.exe`, flags `-b -cpinternal IBM850 -cpstream IBM850`); no R-code was executed.

### Design

- `ASSIGN sampleVal01 = <integer literal>.` repeated N times in one procedure, behind a fixed
  control procedure, with 12 declared variables in every source. Only the statement list varies.
- Groups: `count-increment` (`a = a + 1`, N 0..14), `count-literal` (`a = 7`, N 1..14),
  `count-sequence` (statement j assigns a distinct literal `0x01234567 + j * 0x01010101`, N 1..14),
  `count-spread` (statement j targets variable j, N 2..8), plus a `field` group (N = 3, one literal
  or target at a time).
- One compile path (`...\Temp\progress-r-stride-compile\program.p`) and one `PROPATH` for every case
  and both phases; process working directories are isolated per attempt; every case is compiled
  twice. Normal and `MIN-SIZE` are separate profiles with separate rules.
- Derivation: 56 cases x 2 repeats = 112 compilations per profile, 112/112 accepted.
- Holdout (round 1): counts 16 and 17 for increment, literal and sequence (everything derived was
  at N <= 14), literals `4660` and `1450744508` never seen in derivation, plus exploratory cases
  (negative literal, a new target variable, spread ids). 24/24 compilations per profile.
- Disjointness: no holdout source equals a derivation source (enforced in code and tests). The only
  deliberate repeat is the round-2 anchor.

### What derivation showed (both profiles)

- **Statement frames form one contiguous stack of 32-byte frames in file coordinates.** The literal
  of the statement of age `t` (newest = 0) sits at `A - 32 * t`, stored as a little-endian signed
  32-bit integer. The segment labels (`directory:1`, `directory:43`, `fixed:debug`) only say where
  a frame falls; the stack crosses segment boundaries (so a frame can straddle two segments).
  Anchor `A`: `directory:1` offset 79 in the normal profile, `directory:43` offset 255 in `MIN-SIZE`.
  Located for every N from 2 to 14 in both profiles.
- Literal widths seen in the `field` group: `1`, `255`, `256` (`00 01`), `23130` (`5a 5a`),
  `305419896` (`78 56 34 12`) all occupy the same 4-byte slot.
- The 32-byte window ending 17 bytes after the literal has invariant zero bytes plus `04 04` at
  offsets 9 and 10 for literal assignments (identical in both profiles). `a = a + 1` produces
  different frames. These are candidate bytes, not an opcode claim.
- Segment growth per statement (exact over N 0..14): `directory:1` +112, `fixed:debug` +32 for a
  literal assignment and +72 for `a = a + 1`, `directory:43` constant (320), `fixed:text`
  constant; normal `fixed:init` grows +8 every second statement; whole file +144 (`MIN-SIZE`) or
  alternating +144/+152 (normal) per literal statement.
- A single byte whose value is exactly `N + 18` (normal `directory:1` offset 487, `MIN-SIZE`
  `directory:1` offset 343, plus three more in normal `fixed:init`). The constant matches the
  source line number of `END PROCEDURE`, which is a hypothesis only; it has not been tested by
  shifting the source lines.
- The target variable id (declaration index + 1) is stored in 112-byte records, at `+0` and `+14`
  within the record: for statements `1..N-3` in normal `directory:1` at `643 + 112 * (j - 1)`, and
  for the newest statement in normal `fixed:init` at 60/74. The ids of the two statements before
  the newest were **not located**. Four-byte fields at `directory:1` 207..210 and 527..530 and
  `fixed:debug` 39..42 change on every compilation (pointer-like) and are masked.
- Outside every verified range the file carries compile-time metadata that differs between
  sessions: the header timestamp (`[4,8)`), a two-byte checksum-like value (offsets 581/582 and
  3786/3787 in the normal profile), and a 32-byte high-entropy block (751..782).

### Frozen rule and holdout

Rules were frozen from derivation only and hashed before any holdout was compiled:

- normal: `03dec0d17e12edcca87e19d4491ea7b32d9055f13f1e7e8229d6f9eb398b8932`
- MIN-SIZE: `35225d4c9cd74d8af72caff89f63340b4869c1705f9e8f54817219319dc5bd12`

Each rule states, per profile: exact predicted sizes for every range and the whole file
(linear, constant, or periodic models), the frame stack (stride, anchor, literal encoding), the
invariant frame bytes, and the exact counters. Target-id records are not part of the gate.

Round 1 (held-out counts 16, 17 and literals 4660, 1450744508):

| Item | normal | MIN-SIZE |
|---|---|---|
| range and file sizes for N = 16, 17 (increment, literal, sequence) | 36/36 | 30/30 |
| every literal of N = 16, 17 at the predicted stack position | 4/4 | 4/4 |
| invariant frame bytes | 4/4 | 4/4 |
| counters | 8/8 | 2/2 |
| new literal changes only its slots | **0/2** | **0/2** |

Result: `status=fail`. The new literals did land exactly in the predicted slots (`slot_encoding_ok`
true), but the field gate compared the whole file against a baseline compiled in another session,
and the file header differs by compile-time metadata (timestamp +146 s, the checksum-like pair,
the 32-byte block). The gate was mis-specified; the rule was not contradicted inside any segment.

Round 2 (the single change declared for the second and last time-boxed round: the field gate
compares only bytes inside verified ranges, against an anchor compiled in the same session, with
fresh literals `31337`, `2000000011`, `16777216`; rule files unchanged):

| Profile | Result |
|---|---|
| MIN-SIZE | pass, 3/3 |
| normal | 2/3: `2000000011` fails on `directory:1` offsets 210 and 530 |

Those two offsets are the fourth byte of the volatile pointer-like fields. They were volatile in
36 and 30 of the 56 derivation cells, but in this run both repeats happened to agree there, so the
per-case repeat mask did not cover them.

Post-hoc diagnostic, not a gate: masking every range-relative position that was volatile in any
derivation cell makes the round-2 normal field items pass 3/3 (MIN-SIZE stays 3/3).

### Round 3 (beyond the agreed 2-round time-box)

Run with the user's go-ahead after round 2, as a declared extension of the protocol. Rules
untouched (hashes above). Compile path, `PROPATH` and profile identical to derivation.

- Declared change, fixed before compiling: the field gate keeps round 2's scope (verified ranges,
  same-session anchor) and additionally ignores range-relative positions that were volatile in any
  derivation case (17 positions normal, 12 `MIN-SIZE`). The validator refuses the mask if it ever
  covers a literal slot, so a wrong literal cannot hide behind it.
- New data only: gated counts 18 and 19 (derivation reached 14, round 1 used 16 and 17), field
  literals `777777777`, `1000`, `65535`, plus the declared lit7 anchor. 20/20 compilations per
  profile.

| Item | normal | MIN-SIZE |
|---|---|---|
| range and file sizes (increment, literal, sequence at N = 18, 19) | 36/36 | 30/30 |
| every literal at the predicted stack position | 4/4 | 4/4 |
| invariant frame bytes | 4/4 | 4/4 |
| counters | 8/8 | 2/2 |
| new literal changes only its slots | 3/3 | 3/3 |

Result: `status=pass` in both profiles (0 failed of 55 and of 43 gated items).

Caveats that matter:

- **The mask was not needed this time.** Re-evaluating the three field items with round 2's gate
  (no mask) also passes. The pointer-like fields happened to agree between repeats, so round 3 did
  not exercise the fix. The pass is evidence about fresh data, not about the mask; the mask remains
  justified only by the round-2 post-hoc analysis.
- The validator was adjusted after seeing round 2 fail, so this is not a pre-registered pass in the
  strict sense. Rules, profile and data were never touched to obtain it.
- Round 1's field gate failure and round 2's normal failure stay on the record as results.

### Status

- Rounds: round 1 failed its field gate (validator mis-specification), round 2 passed `MIN-SIZE`
  3/3 and failed one of three items in the normal profile, round 3 passed both profiles on new
  counts and literals. The agreed 2-round time-box was exceeded by one extension.
- What the data supports, with the caveats above: sizes, the frame stack, literal slot
  encoding, the invariant frame bytes and exact counters held on counts (16 to 19) and literals
  never seen in derivation, in both profiles. This is a validated byte-layout rule for N
  consecutive `ASSIGN variable = integer literal` statements in OpenEdge 12.2, not a decoder.
- What it does not support: instruction boundaries as an interpreter sees them, the meaning of any
  byte, the target operand of every statement, expression forms (`a = a + 1`), other statement
  kinds, control flow, other versions, or any functional reconstruction. The decoder/IR gate
  remains blocked and the product remains an inspector/partial reconstructor.

### Evidence (outside git, `C:\Users\daniel_trajano\Documents\progress-r-evidence`)

| File | SHA-256 |
|---|---|
| `stride-derivation-normal-v1\report.json` | `080076b50e99666c5f5b4bf4d0ba082adc5596fc3379f41c7744c83a24e0e780` |
| `stride-derivation-normal-v1\analysis.json` | `9f410a086db6f8904fe023dba8c23f2866e92495103f2ca2431aa12dba697de7` |
| `stride-derivation-min-size-v1\report.json` | `27f554d80e46b2c137814014d0f15e10a6740048929a8eb1dfeb06496a83a58d` |
| `stride-derivation-min-size-v1\analysis.json` | `e406e223941476f45d2146afaa1a4005ded7db3debd7ff36471bb6b6063afdf5` |
| `stride-rule-normal-v1.json` | `03dec0d17e12edcca87e19d4491ea7b32d9055f13f1e7e8229d6f9eb398b8932` |
| `stride-rule-min-size-v1.json` | `35225d4c9cd74d8af72caff89f63340b4869c1705f9e8f54817219319dc5bd12` |
| `stride-holdout-normal-v1\report.json` | `6cfe3945e8de50a11ffb163aa88d84b13547338b902d4bc54047d70a929a7a59` |
| `stride-holdout-min-size-v1\report.json` | `1bfba77ee6ca1d69563085384630ecdad3891f99fcafe8aab340daa96bd54453` |
| `stride-validation-normal-v1.json` | `ece22a96cc803ec4fe93c233f2cbaec7e215ab79f9dc3c3576f32c7379a72beb` |
| `stride-validation-min-size-v1.json` | `2c603d1113818c4cf90abe96f318a4850361cb5961a7f7b885be5be9debf5605` |
| `stride-holdout-round2-normal-v1\report.json` | `8494c733866f5ca02a495a3a96c1cb6ac4d3818d62b66668293cc732977d2a2b` |
| `stride-holdout-round2-min-size-v1\report.json` | `0e4d64d6bab44bb3572158bd804d1b475e0121050b5610a2f125a03a0d0a8b28` |
| `stride-validation-round2-normal-v1.json` | `fa9fd8f66dff6df0481d58ea988687f9949219b39bd670589bdec702a2c9b671` |
| `stride-validation-round2-min-size-v1.json` | `e29b6aeb7b4e1ed809eef9e6b84872b5ee3bad0a497e1468ad08bfea92410450` |
| `stride-holdout-round3-normal-v1\report.json` | `770d55d23f213a635996d03db99c0e4de4c8cea2f4e7130828b05da8c698eebe` |
| `stride-holdout-round3-min-size-v1\report.json` | `ccb2cad7c582625545ccd7cc9c58f6039aed26241dc3fc1db3d250f4169aa3a9` |
| `stride-validation-round3-normal-v1.json` | `04ccb1bf5aa62fdd7042d3a736e8996be5b05f825b5b8c812169464b849f7d96` |
| `stride-validation-round3-min-size-v1.json` | `c83eac0b858a9cab3b9d8c5d33d889056b928b42be73de024811c06cd6878623` |

Reproduce: `--run-openedge-opcode-stride <dir> --stride-phase <phase> --stride-compile-directory <dir>`,
`--analyze-opcode-stride`, `--freeze-opcode-stride-rule`, `--validate-opcode-stride-holdout`
(all require an explicit `--output` and refuse to overwrite). Re-running the CLI on the stored
reports reproduces the stored analyses exactly and the stored validations (round 1 differs only by a
`phase` key added afterwards). Several exploratory probe compilations (N 9..14, target placement)
informed the design before the rule was frozen; they were derivation-side and are not in the
holdout, whose counts (16, 17) and literals were never compiled before the rule was frozen.


## Statement Target Records (stage 2, step B)

Question: which variable does each `ASSIGN` statement assign, and where is that stored? The layout
rule above located the literals; the variable ids of the statements before the newest were still
unlocated.

### Reanalysis of retained derivation artifacts (no compilation)

- The earlier "N-1 and N-2 are missing" was a bookkeeping artifact in two ways. Statement 1 targets
  the first variable in both `spread` and `sequence`, so it never differs. The remaining records were
  filtered out because they lie **outside every verified segment range**: the record stack continues
  past the end of `directory:1` and across the uncovered gap before `fixed:init`.
- The volatile pointer-like fields (`directory:1` 207..210, 527..530) turned out to be unrelated to
  the ids; the ids sit at deterministic positions.

### What was derived

`analyze_target_records` discovers, by search and from `spread` cases only (statement j assigns the
j-th declared variable, compared with `sequence` where every statement assigns the first variable):

- records form one contiguous stack in file coordinates with stride **112** bytes (searched 8..256, a
  single stride is consistent with every spread case N = 4..8);
- each record carries the id twice, at offsets **0 and 14**;
- the newest statement's record is anchored at `fixed:init` start + 60 (normal) and at the end of
  `directory:1` + 99 (`MIN-SIZE`); in the normal profile `directory:1` end + 243 is an equivalent
  anchor, kept as an alternative that must agree;
- id = declaration number + **1** (for these samples `sampleVal01` is stored as 2, `sampleVal12` as
  13); one byte observed; the meaning of id 1 is not examined.

Verification over **every** plain literal-assignment case of the derivation (41 cases per profile,
groups `count-literal`, `count-sequence`, `count-spread`, `field`): 526 record bytes checked, 0
inconsistent, 0 skipped. `count-increment` (`a = a + 1`) was excluded: its record layout was not
analyzed.

### Frozen rule and holdout (first and only round)

Rules were frozen from the derivation analysis and hashed before any target holdout was compiled
(17:54 local):

- normal: `852df461ac8bb166baea325fb11c02e3f56b136f2483e42a380a1cbc02ce2d17`
- MIN-SIZE: `28ac27584bcddb04a7764b518136f7b73e9ae35d69363c3fc6ef277e0962be34`

Holdout `holdout-target` (7 sources per profile, 14/14 compilations accepted, none equal to any earlier
source): `(3,1,2)`, `(2,3,4,5)`, a 9-statement permutation, `6,11` alternating 9 times, a 10-statement
list with repeats, one variable (`sampleVal12`) 11 times, and a 12-statement permutation of all
variables. The identity order, the only order used in derivation, appears in none.

| Item | normal | MIN-SIZE |
|---|---|---|
| every statement's id at both record bytes | 7/7 cases, 116 bytes | 7/7 cases, 116 bytes |
| every alternative anchor predicts the same position | 7/7 | 7/7 |

Result: `status=pass`, 0 failed of 14 gated items in both profiles, with no extra round.

Negative controls on the real holdout (the validator must fail): id constant +2, stride 111, anchor
shifted by one byte and the second field at +15 each fail 7 of 14 (anchor shift: 14 of 14 in the
normal profile); the unmodified rule passes. The reported mismatch names statement and byte.

### Limits

- Covers `ASSIGN sampleValNN = integer literal.` only, OpenEdge 12.2, one compile path, N up to 12,
  the 12 declared variables. The id is one byte; with more than 254 variables the width is unknown.
- The meaning of the id (declaration order of an integer variable in this source) is the observed
  mapping, not a documented format. Other variable types, scopes, parameters, tables, expressions
  (`a = a + 1`) and other statements are not covered.
- Together with the literal layout rule this locates **what is assigned and to which variable** for
  this statement form. It is still not a decoder: there is no instruction boundary or opcode claim,
  and no `.p` was generated or recompiled.

### Evidence (outside git, `Documents\progress-r-evidence`)

| File | SHA-256 |
|---|---|
| `target-analysis-normal-v1.json` | `fe1cba35957d74d57bf173ef383396c6472e99a7b710449c209f581f83bf5aa5` |
| `target-analysis-min-size-v1.json` | `303178351c818082681ab6e959a7ab1ff6086608a196fade1310fa6c7af372ee` |
| `target-rule-normal-v1.json` | `852df461ac8bb166baea325fb11c02e3f56b136f2483e42a380a1cbc02ce2d17` |
| `target-rule-min-size-v1.json` | `28ac27584bcddb04a7764b518136f7b73e9ae35d69363c3fc6ef277e0962be34` |
| `target-holdout-normal-v1\report.json` | `39b2e8d02b9909dc32b82eb602194e2a40288f099490caf1d4382eae44e5e108` |
| `target-holdout-min-size-v1\report.json` | `7533aeff5e81a2132ad61390d7900d3e82534c6fb6575e251008c0bc255d1bba` |
| `target-validation-normal-v1.json` | `b86cd6f7d3a50ab440a2ff804ccdcf91ed7df665e0b1ca00f9cc4e9f288f806e` |
| `target-validation-min-size-v1.json` | `2b08e0ac74739bd4e87138b57de597a64bdfbcce4e384c4802bda3c0bc2377f2` |

Reproduce with `--run-openedge-opcode-stride --stride-phase holdout-target`,
`--analyze-opcode-target-records`, `--freeze-opcode-target-rule` and
`--validate-opcode-target-holdout` (explicit `--output`, no overwrite). Re-running the CLI on the
stored reports reproduces the stored analyses and validations; the stored rule files were written with
CRLF line endings, so a CLI-written rule is equal as JSON but has a different file hash.


## Minimal Reconstruction (stage 4, step D)

Question: with the literal layout and the target records located, can a decoder read the program of
an `ASSIGN variable = integer literal.` sequence **from the R-code bytes alone**, and can a generator
turn it into a `.p` that recompiles to the same bytes?

### Decoder (`assign_decoder.py`) and generator (`assign_generator.py`)

- Rules come from the four hash-pinned frozen rule files (embedded in `assign_rules.py`; a test
  re-derives the table from the evidence files and compares). Nothing is re-fitted.
- The decoder reads bytes only; no source, no manifest. Every statement carries provenance (offset,
  length, rule, confidence). Anything outside the proven family returns `unknown` with a reason.
- Recovered from the bytes: the statement count N (four segment sizes and up to four counters must
  agree on one N), per-statement literal (little-endian int32 in the 32-byte frame stack, fixed frame
  bytes checked), per-statement variable (id byte stored twice per 112-byte record, id = declaration
  number + 1), the 12 variable names (NUL-terminated string table after the `TXS` marker), and the two
  procedure names with their original letter case (NUL-delimited tokens; the normal profile also has
  `PROC` records, which must agree).
- Proven domain: N 2..19 (normal) and 1..19 (MIN-SIZE), literals 0..2147483647, exactly 12 declared
  variables, two procedures, OpenEdge 12.2, one compile path length. A negative literal, `a = a + 1`,
  N outside the domain, a different tail, a different range set or any other statement shape is refused.
- The generator sees only the decoded program. A test enforces it by AST (no file access, one import).

### Findings that came out of a smoke compile (before freezing anything)

A smoke run on two cases that are not in any plan found two real differences:

1. The *counters* of the layout rule are source line numbers: the original has one comment line
   before the first declaration, so a generated source without it was off by exactly one in 13 bytes.
   The generator now emits one comment line whose content is declared not recoverable.
2. In MIN-SIZE the mixed-case procedure names are stored (NUL-delimited, around `fixed:text`/`fixed:debug`)
   next to the upper-cased table entries; the decoder now recovers the case from those tokens.

### Gate (pre-registered before the holdout)

For each profile: every gate case decodes, recompiles and matches the original byte for byte inside
every verified segment range and in file length, after masking bytes volatile between repeats (inside
the original pair, the regenerated pair, or any derivation cell); the mask must never cover a decoded
byte; every control is refused (`a = a + 1`, a negative literal, N = 20 and 24, a variable copy, an
`IF` statement); every `.r` under the read-only reference corpus (445 files) is refused; truncation is
refused and random byte flips never raise. Exploratory cases never gate. Time-box: two rounds.
Compilation only: nothing is executed.

### Round 1 (plan `dbac0727…5ea3`, frozen 19:04)

- MIN-SIZE: **pass**, 0 failed of 16 gated items.
- normal: **fail**, 1 of 16. All 8 gate cases and every control passed; the failing item was
  `control:corruption`: a file truncated by one byte (the last padding byte) still decoded.
  The decoder never verified the file tail. A failure on record, not an inconclusive.

### Round 2 (declared change; plan `db35223a…29a5`, frozen 19:09)

Declared change: a single decoder rule, "the file ends in one non-NUL byte followed by exactly 7 NUL
bytes (normal) or 1 (MIN-SIZE)", observed in 178 of 178 retained compiles per profile. All gate,
control and exploratory sources were replaced by fresh ones (a test checks disjointness from the 16
round-1 source hashes). Because this fix follows an observed failure, a pass is weaker evidence than
a clean first-round pass and is reported that way.

| Item | normal | MIN-SIZE |
|---|---|---|
| 8 gate cases decode and recompile byte-identical in all verified ranges | 8/8 (2219..4727 bytes compared each, 13..17 masked) | 8/8 (1268..3860 compared, 12 masked) |
| 6 controls refused | 6/6 | 6/6 |
| reference corpus refused | 445/445 | 445/445 |
| corruption control (truncations refused, 400 byte flips never raise) | pass | pass |

Result: `status=pass`, 0 failed of 16 gated items in both profiles.

Exploratory (never gating): variable names in non-alphabetical declaration order with different names
decoded and recompiled identical in both profiles (the id follows declaration order, not alphabetical
order). `v = literal.` without the `ASSIGN` keyword is refused (it compiles to different sizes).

### Limits

- Family only: `DEFINE VARIABLE x AS INTEGER NO-UNDO` for 12 variables, a first procedure that only
  returns, a last procedure holding every `ASSIGN`, OpenEdge 12.2, two compile profiles, one source path.
  Those template parts are assumptions the recompilation tests, not facts read from the bytes.
- The content of the one leading comment line is not recoverable.
- This is a functional reconstruction **of one controlled family**, not a general decompiler: no control
  flow, expressions, other types, tables, parameters, other versions. The product remains an inspector /
  partial reconstructor; a decoded file is labelled family-validated, never a general class.
- Normal N = 1 and N = 0 are outside the domain (the counters read other bytes there).

### Evidence (outside git, `Documents\progress-r-evidence`)

| File | SHA-256 |
|---|---|
| `recon-plan-v1.json` | `dbac072758e07007cc70dc25719ad2b44617ed647fa732058591e71040e25ea3` |
| `recon-result-normal-v1.json` | `e9965adbe3665340b3ed6432841be7b6f5169309375d96734e6472b8d11ac21e` |
| `recon-result-min-size-v1.json` | `33d4626b5d3e2c7c0c6027324bf63d3cb9b219ca10d07145ab7d8b00b952f507` |
| `recon-plan-v2.json` | `db35223a94a87f3bd71f573d49038d5103de31ecf1fe064d854453e8b0c429a5` |
| `recon-result-normal-v2.json` | `61b969d26b9f0de42a2d9fd7d64465366a09086ad32eaf41a90674560664b3fa` |
| `recon-result-min-size-v2.json` | `50ae9d12a24aea980a15bb9628592e9d8f14dca4968741ad2b55914019dd0608` |

Retained originals, generated sources and recompiled R-code are under `recon-holdout-<profile>-v1|v2\raw-artifacts`.
Reproduce with `--freeze-reconstruction-plan`, `--run-openedge-reconstruction` and
`--reconstruct-assign-literals R_CODE --output OUT.p` (explicit output, never overwrites, never inside the corpus).
