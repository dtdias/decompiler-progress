"""Read-only structural segment map parser for OpenEdge R-code binaries."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import re
import struct

from .binary_reader import DEFAULT_MAX_BINARY_BYTES, BoundedBinary


RCODE_MAGIC = bytes.fromhex("09d3ce56")
PROC_PATTERN = re.compile(rb"(?:MAIN|PROC)\s+([A-Za-z0-9_-]+)\s+[^\x00]*\x00+")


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

    # Search for procedure markers or fallback to offset table
    proc_matches = list(PROC_PATTERN.finditer(data[: min(8192, total_size)]))
    if proc_matches:
        last_match = proc_matches[-1]
        seg_dir_start = (last_match.end() + 3) & ~3
    else:
        # Fallback for minimal files without procedure declarations
        seg_dir_start = int.from_bytes(data[0x38:0x3c], "little") if total_size >= 0x40 else 0

    if seg_dir_start <= 0 or seg_dir_start >= total_size:
        seg_dir_start = 0

    records: list[SegmentRecord] = []
    if seg_dir_start > 0:
        cur = seg_dir_start
        max_scan = min(seg_dir_start + 512, total_size)
        while cur + 12 <= max_scan:
            v1, v2, v3 = struct.unpack("<III", data[cur : cur + 12])
            # A valid segment record has reasonable ID (1..200), valid offset inside file, and positive size
            if 1 <= v1 <= 200 and 0 < v2 < total_size and 0 < v3 <= total_size:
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

    # Locate text segment (TXS marker)
    txs_pos = data.find(b"TXS\x00")
    text_segment = None
    if txs_pos != -1:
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

    return SegmentMap(
        header=header,
        segment_directory_offset=seg_dir_start,
        procedure_marker_count=max(0, len(proc_matches) - 1) if proc_matches else 0,
        segments=tuple(records),
        text_segment=text_segment,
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
