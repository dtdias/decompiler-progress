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
