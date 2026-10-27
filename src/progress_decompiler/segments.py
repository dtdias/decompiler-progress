"""Read-only structural segment map parser for OpenEdge R-code binaries."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import re
import struct

from .binary_reader import DEFAULT_MAX_BINARY_BYTES, BoundedBinary


RCODE_MAGIC = bytes.fromhex("09d3ce56")
RECORD_PATTERN = re.compile(rb"(?:MAIN|PROC|FUNC|TAB)\s+[^\x00\r\n]+\x00+")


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


@dataclass(frozen=True)
class TextSegmentEvidence:
    offset: int
    marker: str
    payload_size: int | None
    rule: str
    confidence: str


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
    diagnostics: list[str] = []
    if seg_dir_start > 0 and seg_dir_start + 32 <= total_size:
        v1, v2, v3, _ = struct.unpack("<IIII", data[seg_dir_start : seg_dir_start + 16])
        s1, s2, s3, _ = struct.unpack("<IIII", data[seg_dir_start + 16 : seg_dir_start + 32])
        fixed_ranges = ((v1, s1), (v2, s2), (v3, s3))
        if (
            all(0 < offset < total_size and 0 < size <= total_size - offset for offset, size in fixed_ranges)
            and v1 + s1 == v2
        ):
            fixed_table = FixedSegmentTable(
                text_segment_offset=v1,
                text_segment_size=s1,
                debug_segment_offset=v2,
                debug_segment_size=s2,
                init_segment_offset=v3,
                init_segment_size=s3,
            )
        elif v1 + s1 == v2:
            diagnostics.append("fixed_segment_header_v1 rejected: range outside file")

    records: list[SegmentRecord] = []
    if seg_dir_start > 0:
        cur = seg_dir_start + 32 if fixed_table else seg_dir_start
        max_scan = min(seg_dir_start + 512, total_size)
        while cur + 12 <= max_scan:
            v1, v2, v3 = struct.unpack("<III", data[cur : cur + 12])
            # A valid record stays fully within the untrusted input.
            if 1 <= v1 <= 200 and 0 < v2 < total_size and 0 < v3 <= total_size - v2:
                records.append(
                    SegmentRecord(
                        segment_id=v1,
                        offset=v2,
                        size=v3,
                        kind="action_code" if v1 == 1 else f"procedure_segment_{v1}",
                        rule="segment_directory_entry_v1",
                        confidence="structural",
                    )
                )
                cur += 12
            else:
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
            rule="fixed_segment_header_v1",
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


def extract_segments(
    path: Path,
    *,
    max_file_bytes: int = DEFAULT_MAX_BINARY_BYTES,
) -> SegmentMap:
    """Read untrusted file with bounded reader and parse segment structures."""
    binary = BoundedBinary.read(path, max_bytes=max_file_bytes)
    return parse_segments_from_bytes(binary.data)
