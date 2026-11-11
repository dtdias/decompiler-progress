# R-code Format Observations

## Scope

This log records static, reproducible observations about untrusted R-code bytes. It is not an opcode map and must not be used to claim procedure-body recovery or functional decompilation.

## Bounded Input Contract

- `BoundedBinary.read()` rejects files larger than its configured limit before loading bytes.
- `BoundedBinary.read_at()` rejects negative offsets, negative lengths, and ranges outside the loaded file.
- `inspect_r_code()` and `detect_r_code()` use this contract. Their reports retain file SHA-256, observed ranges, and configured byte limit.
- Reports retain a hexdump preview of at most 256 bytes from offset `0`; byte values and ASCII rendering are evidence only, not opcode interpretation.

## Corpus Pairing

- Default pairing is exact relative stem only, for example `nested/sample.r` with `nested/sample.p` or `nested/sample.w`.
- An optional `manifest.json` with format `progress-r-corpus-pairs-v1` may select a pair only when both relative paths and lowercase SHA-256 values match the indexed files.
- Manifest paths cannot be absolute or escape the corpus root. A file cannot appear in more than one manifest pair.
- Source files remain validation oracles. Manifest pairing never authorizes copying source text into reconstruction output.

## Detection Profiles

- Profile registry format is `progress-r-detection-profiles-v1`.
- A profile has an exact byte signature, offset, family, version, output codepage, and evidence identifier.
- Detection returns a family/version/codepage only for exactly one matching profile. No match or multiple matches returns `unknown`.
- The packaged registry intentionally contains no profiles. No R-code family, version, or text encoding has sufficient verified evidence yet.

## Known Evidence

- `referencias/matador.r` has 12 identifiable structural procedure markers.
- `NUL + PROC` marker extraction and printable ASCII sequences are byte observations only. They do not identify instruction boundaries, operands, or codepages.
- `extract_text_evidence()` reports displayable single-byte candidates as ASCII, UTF-8, or CP850 and also scans ASCII-shaped UTF-16LE/BE runs. Every candidate retains its byte interval and `raw_hex`; encoding selection is a text-candidate heuristic, not a verified R-code text-segment rule.
- Documentary `.p` output writes those candidates as CP850 comments and preserves their original bytes in nearby `raw_hex` metadata. Its result class is `partial-non-compilable`; it never emits executable ABL from an unproven opcode mapping.
- A missing text candidate is not proof that the corresponding bytes are non-text: control-byte separators, unsupported encodings, truncation limits, and binary ambiguity remain explicit limitations.
- Existing OpenEdge 12.2.15 controlled samples establish profile-scoped ASSIGN storage/reference correlation and one frozen `REPEAT` action-code byte shape reproduced by an independently revalidated holdout. Neither result identifies instruction boundaries, operands, or opcode semantics; the decoder gate remains blocked.
- A fresh boundary-oriented `REPEAT` rerun reproduced count-like `directory:1` byte shapes (`03 -> 04` and `04 -> 05`) while body/header controls stayed without an action candidate. Procedure-name controls remain confounded by source-name bytes; this is not instruction-boundary, operand, or semantic evidence.
- An equal-length procedure-name control (`Alpha` versus `Bravo`) still changed `directory:1` and `directory:43`, showing that name content itself is a compiler-byte confound. Name controls remain diagnostic only.
- Count discrimination across `REPEAT`, `DO` and `ASSIGN` reproduced normal-profile `REPEAT` byte steps but changed local spans in holdout and lost all holdout action-code candidates under `MIN-SIZE`; no shared instruction boundary or operand follows.

## Segment Bounds

- `fixed_segment_header_v1` is accepted only when text, debug, and init ranges stay fully within the input and text ends at debug start.
- `segment_directory_entry_v1` is accepted only when its full `offset + size` range stays within the input and its payload does not overlap another admitted payload or fixed range. Normal fixed tables may reuse segment IDs; compact directories require unique IDs.
- `compact_min_size_segment_header_v1` additionally requires the table marker, a bounded complete directory, unique IDs, directory entries after the table, and non-overlapping directory/fixed ranges.
- Accepted segment ranges retain the source field offsets that supplied their ID/offset/size or fixed-table offset/size values. Reused normal-directory IDs receive occurrence-qualified range IDs; unique IDs keep the stable `directory:<id>` form.
- The final normal-header `u32` at `table_offset + 28` is observed but has no assigned meaning; it is not treated as a directory count. A valid explicit table candidate takes precedence over fallback scan candidates; multiple fallback compact candidates remain ambiguous.
- Out-of-bounds or conflicting candidates are ignored as untrusted metadata; they are never exposed as structural evidence. Plausible legacy entries rejected for overlap emit a report diagnostic; ordinary invalid scan terminators remain silent.

## Procedure-to-Code Link Audit

- `procedure_code_link_v1` considers only admitted `action_code` and
  `procedure_segment_*` ranges. The range keeps its original ID, bounds, parser
  rule, confidence, and `source_field_offsets`.
- A complete `PROC` record contained by one admitted code range is observed
  metadata. It is not a procedure-body boundary.
- An exact procedure-name byte occurrence inside one admitted code range is a
  `candidate` anchor. Repeated anchors are `ambiguous`; no anchor is
  `unresolved`. These states never identify an opcode, operand, body, or
  execution order.
- `referencias/matador.r` currently yields 3 unique name-anchor candidates, 3
  ambiguous names, and 6 unresolved names; no body link is promoted.
- The controlled `FrameAlpha`/`FrameBeta` sample yields one candidate anchor per
  procedure in `directory:43`. This remains a structural candidate only.
- `--audit-retained-procedure-links` writes `progress-r-procedure-link-audit-v1`
  after checking every retained R-code identity and admitted segment range. The
  audit records slot, R-code hash, record bytes, range provenance, link state,
  and errors without executing input.
- When the source report declares a slot contract, expected coordinates and
  exact `slot_id` values are checked. Missing, unexpected, duplicate, or
  rejected slots make the audit incomplete; coverage counters include admitted
  runs only, while rejected runs retain per-slot diagnostics.
- An invalid declared contract fails closed: runs may retain parsed diagnostics,
  but admission and coverage remain zero.
