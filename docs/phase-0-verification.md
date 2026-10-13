# Phase 0 Verification

## Verified

- `PYTHONPATH=src python -m unittest discover -s tests -v` covers corpus pairing, marker extraction, source-oracle coverage, CP850 output, reports, and isolated compiler configuration.
- `python -m progress_decompiler.cli` reports 12 structural procedure names from `referencias/matador.r`.
- R-code reports include bounded header hex, SHA-256, byte-exact printable ASCII sequences, and source offsets without assuming R-code text encoding.
- `PROC` records are parsed into auditable signatures: procedure offset, raw record, parameter names, raw numeric codes, and malformed fields. Numeric codes remain unmapped unless source evidence confirms them.
- `--diff-r-code <left.r> <right.r>` produces bounded byte hunks with offsets, context hex, hashes, size limits, fixed-block acceleration for large files, and PROC overlap names; output explicitly remains metadata, not opcode interpretation.
- Authorized OpenEdge 12.2.15 experiment runner compiles paired CP850 samples twice in isolated temp directories, records repeatability, compares baseline/variant `.r`, and deletes temporary driver/output files.
- Authorized local run used `C:\Progress\DLC122\bin\_progres.exe`, `DLC=C:\Progress\DLC122`, `WRKDIR=C:\OpenEdge\WRK122`, and OpenEdge alias `IBM850` for CP850; 12/12 compilations returned `ERROR=no` and produced expected procedure markers.
- Stability analyzer uses explicit same-size ASSIGN comparisons plus anchored variable-size alignment, exact-offset volatility masks, bounded stable-span digests, direct offset deltas, and all cross-pair support. Holdout cases are excluded from derivation.
- Authorized same-size run completed 40/40 compilations: five repeats for each of four derivation cases across two batches. All four cases produced 2,130-byte outputs and every comparison had 100/100 cross-pair support.
- `matador.r` yields 12 structural records and 19 parameter records; source declarations validate names/counts only, not body or opcode semantics.
- `matador.w` independently declares the same 12 procedure names; it validates marker coverage only and is never used as reconstruction input.
- Current corpus has 12 exact-stem pairs: 122 source declarations, 114 R-code markers, and 104 confirmed names.
- `--write-controlled-samples <dir>` creates four CP850 single-construct ABL inputs plus hashes; `--compare-controlled-samples <dir> --compiled-r-code-dir <dir>` records only structural marker evidence from explicitly supplied `.r` files.
- `--validate-controlled-samples <dir> --compiler-config <json>` copies each hash-verified input into a temporary directory, runs only the explicitly configured compiler command with `shell=False`, and reads its temporary `.r` output as data.
- CP850 writer round-trips accented ABL text and rejects unrepresentable characters with position data.
- `.vscode/launch.json` exposes `F5: Phase 0 Tests` for the same unittest suite.

## Known Gaps

- Inspector recognizes only `NUL + PROC` procedure-name markers; it does not decode procedure bodies, operands, or control flow.
- Signature records are not opcode interpretation; `direction_code`, `type_code`, and `trailing_code` remain raw evidence.
- Differential hunks are not opcode interpretation; actual OpenEdge-generated sample pairs remain required for that gate.
- OpenEdge experiment output remains `metadata`; repeatability and changed byte regions do not establish opcode semantics by themselves.
- First real run was non-deterministic: repeat hashes differed for all three baseline/variant pairs, with 37/42/45 baseline-vs-variant hunks. These hunks remain unclassified until volatile regions are isolated and controlled repetition proves stability.
- Stability run observed recurring volatile spans, including offsets 4, 189, 1103/1111, 1495/1535, and a trailing span per case. These are observed compiler-output volatility only; they are not assigned semantic meaning.
- The first same-size direct-offset pass produced no surviving anchored candidate because its anchor filter discarded spans. The later audit preserved those spans and froze only a candidate literal-storage codec; the opcode-proof gate remains blocked.
- Stable deltas now remain in reports as `stable_delta_span` when anchors are absent; only spans with unique stable anchors become `anchored_candidate`. Axis summaries distinguish literal-consistent, literal-inconsistent, target-only, and shared-confounded offsets without assigning semantics.
- Derivation freeze confirmed candidate field `[1367,1369)` with observed values `6500`, `6600`, `0101`, and `6500` for literals 101, 102, 257, and target-control 101. Frozen codec predicts `513` as `0102` little-endian; locator uses 64-byte paired anchors, not the global offset. Holdout remains uncompiled at this point.
- Freeze commit `987ea0d` recorded rule SHA-256 `ba0b2b5e756f1350d814af02434b33c5bd9a65e699ccfe640513f512a92c63d1`. Separate blind holdout consumed `assign_b_513` in 10 compilations: `10/10` compiled, unique locator match, and actual `0102` matched prediction. Rule bytes remained unchanged.
- Holdout result remains `metadata`: evidence supports only a profile-scoped candidate literal-storage encoding for the controlled INTEGER shape; it does not establish a literal-pool boundary, instruction operand, opcode, procedure-body recovery, or functional decompilation.
- Same-size delta audit completed 40/40 compilations with 100/100 support per comparison. It found anchored spans shared across literal and target axes, plus unanchored target spans; these remain possible metadata/constant-pool evidence, not opcode or operand proof.
- ASSIGN operand-reference derivation v1 completed 80/80 OpenEdge 12.2.15 compilations: eight fixed-seed cases, two batches, five repeats, uniform 3,732-byte R-code, and 100/100 cross-pair support for all eight derivation comparisons. `RCODE-INFO`, `LISTING`, `XREF`, and `DEBUG-LIST` were emitted as audit-only sidecars; candidate analysis consumed R-code bytes only.
- Operand evidence isolated one profile-scoped literal-reference field (`6500`, `0101`, `0102`, `0103`) and two grouped target-reference fields (`sampleA..sampleD` -> `02..05`). Repeated target fields use one unique paired group locator; no opcode or instruction boundary was assigned.
- Frozen ASSIGN operand profile `openedge_12_2_15_assign_operand_reference_v1.json` has rule SHA-256 `a02f0f49a98a08d5f44bf8e1307a6134ae8e42ab58c43f38703a9dbb761677ca`. Blind holdouts `assign_operand_h1_c513` and `assign_operand_h2_d769` completed 20/20, with unique locator count `1` per field, profile/source hashes matched, and rule SHA unchanged.
- Latest ASSIGN instruction-frame audit completed 160/160 accepted OpenEdge 12.2.15 observations: 80 normal and 80 `MIN-SIZE`, eight fixed-inventory cases, two batches, five repeats. Two transient normal-mode infrastructure failures were retried in fresh attempt directories and accepted; the matrix is complete. Normal output sizes ranged from 2,856 to 3,120 bytes; `MIN-SIZE` output sizes ranged from 2,160 to 2,384 bytes.
- Latest instruction-frame profiles include executable, DLC tree, DLC/bin content, WRKDIR content, mode, and operator-version provenance: normal fingerprint `c061915b8df9c1fe75734e9d95aefa14feff1247c9330024c3e852224145336e`; `MIN-SIZE` fingerprint `21d8d2bf65f0e0c41315064bbd0415bb0c857a06c187f8d0ae2b9b556642f1c5`. DLC tree fingerprint is `85051625d683b0b03cfdf17f662aaa43d92777b60ab10831345c079e8d939954`; DLC/bin content fingerprint is `d9e9a67cbc02319536048336c645de08bd2ee393c7a7d1c882daf894e20d358e`; WRKDIR content fingerprint is `314a5e1db0215e738e17e78b642092257cef795aa6c08c811329780ccb3ca08a`.
- Latest instruction-frame audit report SHA-256 is `8012abec4efeb345942d8bdac2dfce1da24e30a609161cc230695b84f94663c3`; compiler executable SHA-256 is `96c98a49120c7b9c943f754f88f5e60353f088c5a9d977147d58bd5c324e7277`.
- OpenEdge compile slots now use fresh per-attempt directories, retry only `runtime_failed`, timeout, or missing-status infrastructure failures, and retain attempt-level evidence. Compiler errors and missing R-code are not retried. Reports distinguish scheduled slots, accepted observations, failed attempts, and matrix completeness; retries never increase observation counts.
- Stability deltas now support variable-size observations only through `SequenceMatcher` alignment with unique stable anchors. Left/right spans are independent, locator uniqueness is checked across every observation, and ambiguous or unanchored alignments remain inconclusive.
- Latest audit classification exposes partial evidence without widening the claim: `procedure` and `operand` are supported in both modes; `presence` and `order` do not survive `MIN-SIZE` identically; declaration and procedure-name controls remain inconclusive. Overall status remains `inconclusive`, with `opcode=not_identified` and `procedure_body_recovery=not_identified`.
- Controlled samples require an explicitly configured and authorized OpenEdge compiler run; no vendor command syntax or generated R-code is assumed by this repository.
- Corpus coverage gaps are evidence for further format research, not missing source copied into output.
- Source/R-code pairing uses exact relative stems only; metadata-based pairing remains unimplemented.
- Source encoding is reported as `unknown` until a validated detector exists.
- No desktop UI, batch worker, or executable packaging exists.
- ASSIGN operand evidence remains profile-scoped storage/reference correlation. It does not prove that either field is an instruction operand, identify opcode bytes, recover procedure bodies, or establish functional reconstruction.
- ASSIGN instruction-frame audit remains inconclusive: procedure and operand differentials survived both modes, presence/order frame candidates were only partial across modes, declaration/procedure-name controls were not fully anchored, and the frame candidates overlap source-metadata signatures. No instruction-frame rule was frozen.
- Result class remains `metadata`; this phase is not functional decompilation.
