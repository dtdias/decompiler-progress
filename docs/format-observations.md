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
- Existing OpenEdge 12.2.15 controlled samples establish profile-scoped ASSIGN storage/reference correlation only. The opcode gate remains blocked.

## Segment Bounds

- `fixed_segment_header_v1` is accepted only when text, debug, and init ranges stay fully within the input and text ends at debug start.
- `segment_directory_entry_v1` is accepted only when its full `offset + size` range stays within the input.
- `compact_min_size_segment_header_v1` additionally requires the table marker, a bounded complete directory, unique IDs, directory entries after the table, and non-overlapping directory/fixed ranges.
- Out-of-bounds candidates are ignored as untrusted metadata; they are never exposed as structural evidence. Rejected fixed-header candidates emit a report diagnostic.
