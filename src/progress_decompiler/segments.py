"""Read-only structural segment map parser for OpenEdge R-code binaries."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from pathlib import Path
import re
import struct

from .binary_reader import DEFAULT_MAX_BINARY_BYTES, BoundedBinary


RCODE_MAGIC = bytes.fromhex("09d3ce56")
RECORD_PATTERN = re.compile(rb"(?:MAIN|PROC|FUNC|TAB)\s+[^\x00\r\n]+\x00+")
EXT_RECORD_PATTERN = re.compile(rb"(?<![^\x00])EXT\s+[^\x00\r\n]+\x00")


@dataclass(frozen=True)
class RCodeHeader:
    magic_hex: str
    timestamp: int
    crc: int
    version: int


@dataclass(frozen=True)
class SegmentRecord:
    segment_id: int
    offset: int
    size: int
    kind: str
    rule: str
    confidence: str
    source_field_offsets: tuple[int, ...] = ()


@dataclass(frozen=True)
class FixedSegmentTable:
    text_segment_offset: int
    text_segment_size: int
    debug_segment_offset: int
    debug_segment_size: int
    init_segment_offset: int
    init_segment_size: int
    rule: str = "fixed_segment_header_v1"
    confidence: str = "structural"
    table_offset: int | None = None


@dataclass(frozen=True)
class TextSegmentEvidence:
    offset: int
    marker: str
    payload_size: int | None
    rule: str
    confidence: str


@dataclass(frozen=True)
class VerifiedSegmentRange:
    range_id: str
    offset: int
    size: int
    kind: str
    source: str
    rule: str
    confidence: str
    source_field_offsets: tuple[int, ...] = ()

    @property
    def end(self) -> int:
        return self.offset + self.size

    def as_dict(self) -> dict[str, object]:
        return {
            "range_id": self.range_id,
            "offset": self.offset,
            "end_exclusive": self.end,
            "size": self.size,
            "kind": self.kind,
            "source": self.source,
            "rule": self.rule,
            "confidence": self.confidence,
            "source_field_offsets": list(self.source_field_offsets),
        }


@dataclass(frozen=True)
class SegmentMap:
    header: RCodeHeader
    segment_directory_offset: int
    procedure_marker_count: int
    segments: tuple[SegmentRecord, ...]
    text_segment: TextSegmentEvidence | None
    total_file_size: int
    fixed_table: FixedSegmentTable | None = None
    diagnostics: tuple[str, ...] = ()
    result_class: str = "metadata"
    claim: str = "Structural segment table extraction only; bytecodes are not interpreted."

    def as_dict(self) -> dict[str, object]:
        return {
            "result_class": self.result_class,
            "claim": self.claim,
            "header": asdict(self.header),
            "segment_directory_offset": self.segment_directory_offset,
            "procedure_marker_count": self.procedure_marker_count,
            "segments": [asdict(item) for item in self.segments],
            "text_segment": asdict(self.text_segment) if self.text_segment else None,
            "fixed_table": asdict(self.fixed_table) if self.fixed_table else None,
            "diagnostics": list(self.diagnostics),
            "total_file_size": self.total_file_size,
        }


def _fixed_segment_table_at(
    data: bytes,
    offset: int,
    *,
    require_marker: bool = True,
) -> FixedSegmentTable | None:
    """Parse one candidate fixed table without assigning meaning to payload bytes."""
    if offset < 0 or offset + 32 > len(data):
        return None
    v1, v2, v3, marker = struct.unpack("<IIII", data[offset : offset + 16])
    s1, s2, s3, _directory_count = struct.unpack(
        "<IIII", data[offset + 16 : offset + 32]
    )
    first_ranges_valid = (
        0 < v1 < len(data)
        and 0 < v2 < len(data)
        and 0 < s1 <= len(data) - v1
        and 0 < s2 <= len(data) - v2
        and v1 + s1 == v2
    )
    if not first_ranges_valid:
        return None
    if v3 == 0 and s3 == 0:
        if marker != v1:
            return None
        rule = "compact_min_size_segment_header_v1"
    elif 0 < v3 < len(data) and 0 < s3 <= len(data) - v3:
        if require_marker and marker != v1:
            return None
        rule = "fixed_segment_header_v1"
    else:
        return None
    return FixedSegmentTable(
        text_segment_offset=v1,
        text_segment_size=s1,
        debug_segment_offset=v2,
        debug_segment_size=s2,
        init_segment_offset=v3,
        init_segment_size=s3,
        rule=rule,
        table_offset=offset,
    )


def _padded_fixed_segment_table_after_records(
    data: bytes,
    segment_directory_offset: int,
    records_matches: list[re.Match[bytes]],
) -> FixedSegmentTable | None:
    """Admit table beginning at one NUL consumed by the final record marker."""
    if not records_matches:
        return None
    candidate_offset = segment_directory_offset - 4
    if candidate_offset < 0 or data[candidate_offset : candidate_offset + 1] != b"\x00":
        return None
    if records_matches[-1].end() != candidate_offset + 1:
        return None
    candidate = _fixed_segment_table_at(data, candidate_offset, require_marker=True)
    if candidate is None or candidate.rule != "fixed_segment_header_v1":
        return None
    return replace(candidate, rule="fixed_segment_header_after_record_padding_v1")


def _fixed_segment_table_candidates_after_ext_records(
    data: bytes,
) -> tuple[list[FixedSegmentTable], tuple[str, ...]]:
    """Find strict fixed-table candidates after the final EXT record only."""
    ext_matches = list(EXT_RECORD_PATTERN.finditer(data[: min(32768, len(data))]))
    if not ext_matches:
        return [], ()
    scan_start = (ext_matches[-1].end() + 3) & ~3
    scan_end = min(len(data) - 32, 32768)
    candidates: list[FixedSegmentTable] = []
    rejection_diagnostics: set[str] = set()
    for candidate_offset in range(scan_start, scan_end + 1, 4):
        candidate = _fixed_segment_table_at(data, candidate_offset, require_marker=True)
        if candidate is None:
            continue
        if candidate.rule == "compact_min_size_segment_header_v1":
            directory_records = _compact_directory_entries_after_table(
                data, candidate_offset, candidate
            )
            if directory_records is None:
                rejection_diagnostics.add(
                    "compact_min_size_segment_header_v1 rejected: post-EXT fallback requires validated directory"
                )
            else:
                candidates.append(candidate)
        elif _validated_legacy_directory_after_table(data, candidate) is None:
            rejection_diagnostics.add(
                "fixed_segment_header_v1 rejected: post-EXT fallback requires validated directory"
            )
        else:
            candidates.append(candidate)
    return candidates, tuple(sorted(rejection_diagnostics))


def _fixed_protected_ranges(fixed_table: FixedSegmentTable) -> list[tuple[int, int]]:
    protected = [
        (
            fixed_table.text_segment_offset,
            fixed_table.text_segment_offset + fixed_table.text_segment_size,
        ),
        (
            fixed_table.debug_segment_offset,
            fixed_table.debug_segment_offset + fixed_table.debug_segment_size,
        ),
    ]
    if fixed_table.init_segment_size:
        protected.append(
            (
                fixed_table.init_segment_offset,
                fixed_table.init_segment_offset + fixed_table.init_segment_size,
            )
        )
    if fixed_table.table_offset is not None:
        protected.append((fixed_table.table_offset, fixed_table.table_offset + 32))
    return protected


def _compact_directory_entries_after_table(
    data: bytes,
    offset: int,
    fixed_table: FixedSegmentTable,
) -> tuple[SegmentRecord, ...] | None:
    """Return exactly the validated entries declared by a compact table."""
    if offset < 0 or offset + 32 > len(data):
        return None
    directory_count = int.from_bytes(data[offset + 28 : offset + 32], "little")
    if not 1 <= directory_count <= 64:
        return None
    cursor = offset + 32
    directory_end = cursor + directory_count * 12
    if directory_end > len(data):
        return None
    seen_ids: set[int] = set()
    seen_ranges: list[tuple[int, int]] = []
    protected_ranges = _fixed_protected_ranges(fixed_table)
    entries: list[SegmentRecord] = []
    for _ in range(directory_count):
        if cursor + 12 > len(data):
            return None
        segment_id, segment_offset, segment_size = struct.unpack(
            "<III", data[cursor : cursor + 12]
        )
        segment_end = segment_offset + segment_size
        if (
            not 1 <= segment_id <= 200
            or segment_id in seen_ids
            or not 0 < segment_offset < len(data)
            or not 0 < segment_size <= len(data) - segment_offset
            or segment_offset < directory_end
            or any(
                segment_offset < protected_end and protected_start < segment_end
                for protected_start, protected_end in protected_ranges
            )
            or any(
                segment_offset < previous_end and previous_start < segment_end
                for previous_start, previous_end in seen_ranges
            )
        ):
            return None
        seen_ids.add(segment_id)
        seen_ranges.append((segment_offset, segment_end))
        entries.append(
            SegmentRecord(
                segment_id=segment_id,
                offset=segment_offset,
                size=segment_size,
                kind="action_code" if segment_id == 1 else f"procedure_segment_{segment_id}",
                rule="segment_directory_entry_v1",
                confidence="structural",
                source_field_offsets=(cursor, cursor + 4, cursor + 8),
            )
        )
        cursor += 12
    return tuple(entries)


def _legacy_directory_record_at(
    data: bytes,
    cursor: int,
    *,
    protected_ranges: list[tuple[int, int]],
    seen_ranges: list[tuple[int, int]],
) -> tuple[SegmentRecord | None, str | None]:
    if cursor < 0 or cursor + 12 > len(data):
        return None, None
    segment_id, segment_offset, segment_size = struct.unpack(
        "<III", data[cursor : cursor + 12]
    )
    segment_end = segment_offset + segment_size
    if (
        not 1 <= segment_id <= 200
        or not 0 < segment_offset < len(data)
        or not 0 < segment_size <= len(data) - segment_offset
    ):
        return None, None
    if any(
        segment_offset < protected_end and protected_start < segment_end
        for protected_start, protected_end in protected_ranges
    ):
        return None, "payload overlaps fixed range"
    if any(
        segment_offset < previous_end and previous_start < segment_end
        for previous_start, previous_end in seen_ranges
    ):
        return None, "payload overlaps admitted segment range"
    return (
        SegmentRecord(
            segment_id=segment_id,
            offset=segment_offset,
            size=segment_size,
            kind="action_code" if segment_id == 1 else f"procedure_segment_{segment_id}",
            rule="segment_directory_entry_v1",
            confidence="structural",
            source_field_offsets=(cursor, cursor + 4, cursor + 8),
        ),
        None,
    )


def _validated_legacy_directory_after_table(
    data: bytes,
    fixed_table: FixedSegmentTable,
) -> tuple[SegmentRecord, ...] | None:
    """Require at least one contiguous legacy directory record after a table."""
    if fixed_table.table_offset is None:
        return None
    cursor = fixed_table.table_offset + 32
    max_scan = min(cursor + 512, len(data))
    protected_ranges = _fixed_protected_ranges(fixed_table)
    seen_ranges: list[tuple[int, int]] = []
    entries: list[SegmentRecord] = []
    while cursor + 12 <= max_scan:
        record, rejection_reason = _legacy_directory_record_at(
            data,
            cursor,
            protected_ranges=protected_ranges,
            seen_ranges=seen_ranges,
        )
        if record is None:
            if rejection_reason is not None:
                return None
            break
        entries.append(record)
        seen_ranges.append((record.offset, record.offset + record.size))
        cursor += 12
    return tuple(entries) if entries else None


def parse_segments_from_bytes(data: bytes) -> SegmentMap:
    """Parse header and segment directory from untrusted R-code bytes; never execute."""
    total_size = len(data)
    if total_size < 64:
        raise ValueError(f"R-code binary too small: {total_size} bytes (minimum is 64)")
    if data[:4] != RCODE_MAGIC:
        raise ValueError(f"Unrecognized R-code magic signature: {data[:4].hex()}")

    magic_val, timestamp = struct.unpack("<II", data[:8])
    crc = int.from_bytes(data[12:14], "little")
    version = int.from_bytes(data[14:16], "little")

    header = RCodeHeader(
        magic_hex=f"0x{magic_val:08x}",
        timestamp=timestamp,
        crc=crc,
        version=version,
    )

    # Search for definition records (MAIN, PROC, FUNC, TAB)
    records_matches = list(RECORD_PATTERN.finditer(data[: min(32768, total_size)]))
    if records_matches:
        last_match = records_matches[-1]
        seg_dir_start = (last_match.end() + 3) & ~3
    else:
        seg_dir_start = int.from_bytes(data[0x38:0x3c], "little") if total_size >= 0x40 else 0

    if seg_dir_start <= 0 or seg_dir_start >= total_size:
        seg_dir_start = 0

    fixed_table: FixedSegmentTable | None = None
    compact_directory_records: tuple[SegmentRecord, ...] | None = None
    diagnostics: list[str] = []
    rejected_fixed_table_reason: str | None = None
    if seg_dir_start > 0 and seg_dir_start + 32 <= total_size:
        candidate = _fixed_segment_table_at(data, seg_dir_start, require_marker=False)
        if candidate is not None and candidate.rule == "compact_min_size_segment_header_v1":
            directory_records = _compact_directory_entries_after_table(
                data, seg_dir_start, candidate
            )
            if directory_records is not None:
                fixed_table = candidate
                compact_directory_records = directory_records
            else:
                rejected_fixed_table_reason = (
                    "compact_min_size_segment_header_v1 rejected: directory incomplete or overlapping"
                )
        else:
            fixed_table = candidate
        if fixed_table is None and rejected_fixed_table_reason is None:
            v1, v2, v3, _ = struct.unpack(
                "<IIII", data[seg_dir_start : seg_dir_start + 16]
            )
            s1, _, s3, _ = struct.unpack(
                "<IIII", data[seg_dir_start + 16 : seg_dir_start + 32]
            )
            if v1 + s1 == v2:
                if v3 == 0 and s3 == 0:
                    rejected_fixed_table_reason = (
                        "compact_min_size_segment_header_v1 rejected: marker or range invalid"
                    )
                else:
                    rejected_fixed_table_reason = "fixed_segment_header_v1 rejected: range outside file"

    if fixed_table is None and not records_matches:
        compact_candidates: list[
            tuple[int, FixedSegmentTable, tuple[SegmentRecord, ...]]
        ] = []
        scan_end = min(total_size - 32, 512)
        for candidate_offset in range(0, max(0, scan_end + 1), 4):
            candidate = _fixed_segment_table_at(data, candidate_offset)
            if candidate is None or candidate.rule != "compact_min_size_segment_header_v1":
                continue
            directory_records = _compact_directory_entries_after_table(
                data, candidate_offset, candidate
            )
            if directory_records is not None:
                compact_candidates.append((candidate_offset, candidate, directory_records))
        if len(compact_candidates) == 1:
            seg_dir_start, fixed_table, compact_directory_records = compact_candidates[0]
        elif len(compact_candidates) > 1:
            diagnostics.append("compact_min_size_segment_header_v1 is ambiguous")

    if fixed_table is None and records_matches:
        padded_table = _padded_fixed_segment_table_after_records(
            data,
            seg_dir_start,
            records_matches,
        )
        if padded_table is not None:
            fixed_table = padded_table
            seg_dir_start = padded_table.table_offset or 0

    if fixed_table is None:
        ext_candidates, ext_rejection_diagnostics = _fixed_segment_table_candidates_after_ext_records(data)
        diagnostics.extend(ext_rejection_diagnostics)
        if len(ext_candidates) == 1:
            fixed_table = replace(
                ext_candidates[0],
                rule="fixed_segment_header_after_ext_records_v1",
            )
            seg_dir_start = ext_candidates[0].table_offset or 0
        elif len(ext_candidates) > 1:
            diagnostics.append("fixed_segment_header_after_ext_records_v1 is ambiguous")

    if fixed_table is None and rejected_fixed_table_reason and not diagnostics:
        diagnostics.append(rejected_fixed_table_reason)

    records: list[SegmentRecord] = list(compact_directory_records or ())
    if compact_directory_records is None and seg_dir_start > 0:
        cur = seg_dir_start + 32 if fixed_table else seg_dir_start
        max_scan = min(seg_dir_start + 512, total_size)
        protected_ranges = _fixed_protected_ranges(fixed_table) if fixed_table else []
        seen_ranges = [
            (record.offset, record.offset + record.size) for record in records
        ]
        while cur + 12 <= max_scan:
            record, rejection_reason = _legacy_directory_record_at(
                data,
                cur,
                protected_ranges=protected_ranges,
                seen_ranges=seen_ranges,
            )
            if record is not None:
                records.append(record)
                seen_ranges.append((record.offset, record.offset + record.size))
                cur += 12
            else:
                if rejection_reason is not None:
                    diagnostics.append(
                        f"segment_directory_entry_v1 rejected at offset {cur}: {rejection_reason}"
                    )
                    break
                if records:
                    break
                cur += 4

    # Locate text segment: prefer fixed table if verified, or search TXS marker
    text_segment = None
    txs_pos = data.find(b"TXS\x00")
    if fixed_table is not None:
        text_segment = TextSegmentEvidence(
            offset=fixed_table.text_segment_offset,
            marker="TXS" if txs_pos != -1 else "TXT_TABLE",
            payload_size=fixed_table.text_segment_size,
            rule=fixed_table.rule,
            confidence="structural",
        )
    elif txs_pos != -1:
        payload_size = None
        if txs_pos >= 4:
            size_candidate = int.from_bytes(data[txs_pos - 4 : txs_pos], "little")
            if 0 < size_candidate < total_size:
                payload_size = size_candidate
        text_segment = TextSegmentEvidence(
            offset=txs_pos,
            marker="TXS",
            payload_size=payload_size,
            rule="txs_text_marker_v1",
            confidence="structural",
        )

    # Count procedures/functions declared
    proc_func_count = sum(
        1 for m in records_matches if m.group(0).startswith((b"PROC", b"FUNC"))
    )

    return SegmentMap(
        header=header,
        segment_directory_offset=seg_dir_start,
        procedure_marker_count=proc_func_count,
        segments=tuple(records),
        text_segment=text_segment,
        fixed_table=fixed_table,
        diagnostics=tuple(diagnostics),
        total_file_size=total_size,
    )


def verified_segment_ranges(segment_map: SegmentMap) -> tuple[VerifiedSegmentRange, ...]:
    """Return non-overlapping ranges whose bounds passed structural validation."""
    segment_id_counts: dict[int, int] = {}
    for segment in segment_map.segments:
        segment_id_counts[segment.segment_id] = segment_id_counts.get(segment.segment_id, 0) + 1
    segment_id_occurrences: dict[int, int] = {}
    ranges: list[VerifiedSegmentRange] = []
    for segment in segment_map.segments:
        occurrence = segment_id_occurrences.get(segment.segment_id, 0) + 1
        segment_id_occurrences[segment.segment_id] = occurrence
        range_id = (
            f"directory:{segment.segment_id}"
            if segment_id_counts[segment.segment_id] == 1
            else f"directory:{segment.segment_id}:{occurrence}"
        )
        ranges.append(
            VerifiedSegmentRange(
                range_id=range_id,
                offset=segment.offset,
                size=segment.size,
                kind=segment.kind,
                source="segment_directory",
                rule=segment.rule,
                confidence=segment.confidence,
                source_field_offsets=segment.source_field_offsets,
            )
        )
    if segment_map.fixed_table is not None:
        fixed = segment_map.fixed_table
        ranges.extend(
            (
                VerifiedSegmentRange(
                    range_id="fixed:text",
                    offset=fixed.text_segment_offset,
                    size=fixed.text_segment_size,
                    kind="text",
                    source="fixed_segment_table",
                    rule=fixed.rule,
                    confidence=fixed.confidence,
                    source_field_offsets=(
                        fixed.table_offset,
                        fixed.table_offset + 16,
                    )
                    if fixed.table_offset is not None
                    else (),
                ),
                VerifiedSegmentRange(
                    range_id="fixed:debug",
                    offset=fixed.debug_segment_offset,
                    size=fixed.debug_segment_size,
                    kind="debug",
                    source="fixed_segment_table",
                    rule=fixed.rule,
                    confidence=fixed.confidence,
                    source_field_offsets=(
                        fixed.table_offset + 4,
                        fixed.table_offset + 20,
                    )
                    if fixed.table_offset is not None
                    else (),
                ),
            )
        )
        if fixed.init_segment_size:
            ranges.append(
                VerifiedSegmentRange(
                    range_id="fixed:init",
                    offset=fixed.init_segment_offset,
                    size=fixed.init_segment_size,
                    kind="init",
                    source="fixed_segment_table",
                    rule=fixed.rule,
                    confidence=fixed.confidence,
                    source_field_offsets=(
                        fixed.table_offset + 8,
                        fixed.table_offset + 24,
                    )
                    if fixed.table_offset is not None
                    else (),
                )
            )

    if len({item.range_id for item in ranges}) != len(ranges):
        raise ValueError("segment range identity is ambiguous")
    ordered = sorted(ranges, key=lambda item: (item.offset, item.end, item.range_id))
    previous: VerifiedSegmentRange | None = None
    for item in ordered:
        if item.offset < 0 or item.size <= 0 or item.end > segment_map.total_file_size:
            raise ValueError(f"segment range outside file: {item.range_id}")
        if any(
            source_offset < 0
            or source_offset + 4 > segment_map.total_file_size
            for source_offset in item.source_field_offsets
        ):
            raise ValueError(f"segment provenance outside file: {item.range_id}")
        if previous is not None and item.offset < previous.end:
            raise ValueError(
                f"overlapping verified segment ranges: {previous.range_id}, {item.range_id}"
            )
        previous = item
    return tuple(ordered)


def segment_byte_evidence(data: bytes) -> dict[str, object]:
    """Describe verified segment bytes without interpreting their contents."""
    segment_map = parse_segments_from_bytes(data)
    if segment_map.fixed_table is None:
        return {
            "status": "unavailable",
            "result_class": "metadata",
            "claim": "Segment boundaries unavailable; heuristic directory records are not admitted.",
            "parser": "progress_decompiler.segments.segment_byte_evidence",
            "reason": "verified fixed segment table is absent",
            "total_file_size": len(data),
            "segment_map": segment_map.as_dict(),
            "ranges": [],
            "uncovered_ranges": [],
        }
    ranges = verified_segment_ranges(segment_map)
    evidence_ranges = []
    for item in ranges:
        payload = data[item.offset : item.end]
        evidence_ranges.append(
            {
                **item.as_dict(),
                "sha256": sha256(payload).hexdigest(),
            }
        )

    uncovered: list[dict[str, int]] = []
    cursor = 0
    for item in ranges:
        if cursor < item.offset:
            uncovered.append(
                {"offset": cursor, "end_exclusive": item.offset, "size": item.offset - cursor}
            )
        cursor = item.end
    if cursor < len(data):
        uncovered.append(
            {"offset": cursor, "end_exclusive": len(data), "size": len(data) - cursor}
        )
    return {
        "status": "observed",
        "result_class": "metadata",
        "claim": "Verified segment ranges and byte hashes only; segment contents are not interpreted.",
        "parser": "progress_decompiler.segments.segment_byte_evidence",
        "total_file_size": len(data),
        "segment_map": segment_map.as_dict(),
        "ranges": evidence_ranges,
        "uncovered_ranges": uncovered,
    }


def segment_layout_summary(data: bytes) -> dict[str, object]:
    """Summarize admitted layout and diagnostic candidates without expanding scope."""
    segment_map = parse_segments_from_bytes(data)
    definition_records = list(RECORD_PATTERN.finditer(data[: min(32768, len(data))]))
    record_tags = Counter(
        match.group(0).split(None, 1)[0].decode("ascii") for match in definition_records
    )
    pre_directory_candidate = None
    if segment_map.fixed_table is None:
        candidate_offset = segment_map.segment_directory_offset - 4
        candidate = _fixed_segment_table_at(
            data,
            candidate_offset,
            require_marker=False,
        )
        if candidate is not None:
            pre_directory_candidate = asdict(candidate)
    return {
        "status": "fixed_table_admitted" if segment_map.fixed_table else "fixed_table_absent",
        "segment_directory_offset": segment_map.segment_directory_offset,
        "segment_count": len(segment_map.segments),
        "text_marker": segment_map.text_segment.marker if segment_map.text_segment else None,
        "fixed_table": asdict(segment_map.fixed_table) if segment_map.fixed_table else None,
        "pre_directory_fixed_table_candidate": pre_directory_candidate,
        "candidate_policy": (
            "diagnostic_only; candidate is not admitted as a fixed table"
            if pre_directory_candidate is not None
            else None
        ),
        "definition_records": {
            "count": len(definition_records),
            "first_end": definition_records[0].end() if definition_records else None,
            "last_end": definition_records[-1].end() if definition_records else None,
            "tag_counts": dict(sorted(record_tags.items())),
        },
        "ext_record_count": len(EXT_RECORD_PATTERN.findall(data[: min(32768, len(data))])),
        "diagnostics": list(segment_map.diagnostics),
    }


def extract_segments(
    path: Path,
    *,
    max_file_bytes: int = DEFAULT_MAX_BINARY_BYTES,
) -> SegmentMap:
    """Read untrusted file with bounded reader and parse segment structures."""
    binary = BoundedBinary.read(path, max_bytes=max_file_bytes)
    return parse_segments_from_bytes(binary.data)
