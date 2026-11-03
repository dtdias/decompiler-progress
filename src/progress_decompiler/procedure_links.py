"""Conservative structural links from PROC records to admitted code ranges."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Sequence

from .procedure_records import ProcedureRecord
from .segments import VerifiedSegmentRange


LINK_RULE = "procedure_code_link_v1"
CODE_KINDS = frozenset({"action_code"})
CODE_KIND_PREFIX = "procedure_segment_"


@dataclass(frozen=True)
class ProcedureCodeLink:
    """One bounded association attempt; this is not a procedure-body claim."""

    procedure_name: str
    procedure_record_offset: int
    procedure_record_rule: str
    procedure_record_confidence: str
    record_span_start: int | None
    record_span_end: int | None
    status: str
    relation: str
    candidate_ranges: tuple[VerifiedSegmentRange, ...]
    name_anchor_offsets: tuple[int, ...]
    diagnostics: tuple[str, ...]
    rule: str = LINK_RULE
    confidence: str = "structural"

    def as_dict(self) -> dict[str, object]:
        result = asdict(self)
        result["candidate_ranges"] = [item.as_dict() for item in self.candidate_ranges]
        result["name_anchor_offsets"] = list(self.name_anchor_offsets)
        result["diagnostics"] = list(self.diagnostics)
        return result


def _is_code_range(item: VerifiedSegmentRange) -> bool:
    return item.kind in CODE_KINDS or item.kind.startswith(CODE_KIND_PREFIX)


def _record_span(record: ProcedureRecord) -> tuple[int, int] | None:
    """Return parser-provided source span; never reconstruct it heuristically."""
    if (
        record.record_start is None
        or record.record_end is None
        or record.record_start < 0
        or record.record_start >= record.record_end
    ):
        return None
    return record.record_start, record.record_end


def _validate_ranges(
    ranges: Sequence[VerifiedSegmentRange],
    data_size: int,
) -> tuple[VerifiedSegmentRange, ...]:
    ordered = tuple(sorted(ranges, key=lambda item: (item.offset, item.end, item.range_id)))
    seen_ids: set[str] = set()
    previous: VerifiedSegmentRange | None = None
    for item in ordered:
        if item.range_id in seen_ids:
            raise ValueError(f"duplicate segment range identity: {item.range_id}")
        seen_ids.add(item.range_id)
        if item.offset < 0 or item.size <= 0 or item.end > data_size:
            raise ValueError(f"segment range outside data: {item.range_id}")
        if any(
            source_offset < 0 or source_offset + 4 > data_size
            for source_offset in item.source_field_offsets
        ):
            raise ValueError(f"segment provenance outside data: {item.range_id}")
        if previous is not None and item.offset < previous.end:
            raise ValueError(
                f"overlapping segment ranges: {previous.range_id}, {item.range_id}"
            )
        previous = item
    return ordered


def _name_anchors(
    data: bytes,
    name: str,
    ranges: Sequence[VerifiedSegmentRange],
) -> list[tuple[VerifiedSegmentRange, int]]:
    name_bytes = name.encode("ascii")
    anchors: list[tuple[VerifiedSegmentRange, int]] = []
    for item in ranges:
        cursor = item.offset
        while cursor < item.end:
            position = data.find(name_bytes, cursor, item.end)
            if position < 0:
                break
            if (
                position + len(name_bytes) <= item.end
                and not _name_byte(data, position - 1, item.offset, item.end)
                and not _name_byte(data, position + len(name_bytes), item.offset, item.end)
            ):
                anchors.append((item, position))
            cursor = position + 1
    return anchors


def _name_byte(data: bytes, position: int, lower_bound: int, upper_bound: int) -> bool:
    """Return whether position carries a procedure-name character."""
    if position < lower_bound or position >= upper_bound or position >= len(data):
        return False
    value = data[position]
    return (
        0x41 <= value <= 0x5A
        or 0x61 <= value <= 0x7A
        or 0x30 <= value <= 0x39
        or value in (0x5F, 0x2D)
    )


def link_procedure_records_to_code_ranges(
    records: Sequence[ProcedureRecord],
    data: bytes,
    ranges: Sequence[VerifiedSegmentRange],
) -> tuple[ProcedureCodeLink, ...]:
    """Associate PROC records with verified code containers without decoding bytes.

    A direct record-span containment is observed metadata. An exact procedure-name
    occurrence inside one admitted code range is only a candidate anchor because
    names can be stored as metadata or references. No result identifies a body,
    instruction boundary, opcode, operand, or execution order.
    """
    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")
    validated_ranges = _validate_ranges(ranges, len(data))
    code_ranges = tuple(item for item in validated_ranges if _is_code_range(item))
    output: list[ProcedureCodeLink] = []

    for record in records:
        span = _record_span(record)
        diagnostics: list[str] = []
        if span is not None and span[1] > len(data):
            diagnostics.append("PROC record span exceeds data")
            span = None
        if span is not None:
            try:
                raw = bytes.fromhex(record.raw_hex or "")
            except ValueError:
                raw = b""
            if (
                not raw
                or len(raw) != span[1] - span[0]
                or data[span[0] : span[1]] != raw
            ):
                diagnostics.append("PROC record bytes do not match stored raw hex")
                span = None

        direct_ranges = tuple(
            item
            for item in code_ranges
            if span is not None and item.offset <= span[0] and span[1] <= item.end
        )
        anchors = _name_anchors(data, record.name, code_ranges)
        anchor_ranges: list[VerifiedSegmentRange] = []
        for item, _position in anchors:
            if item not in anchor_ranges:
                anchor_ranges.append(item)

        if len(direct_ranges) == 1:
            status = "observed"
            relation = "record_span"
            candidate_ranges = direct_ranges
            diagnostics.append("record span is contained by an admitted code range")
        elif len(direct_ranges) > 1:
            status = "ambiguous"
            relation = "record_span"
            candidate_ranges = direct_ranges
            diagnostics.append("record span is contained by multiple code ranges")
        elif anchors:
            status = "candidate" if len(anchors) == 1 else "ambiguous"
            relation = "name_anchor"
            candidate_ranges = tuple(anchor_ranges)
            diagnostics.append(
                "exact name anchor only; it does not establish a procedure body boundary"
            )
        else:
            status = "unresolved"
            relation = "none"
            candidate_ranges = ()
            if not code_ranges:
                diagnostics.append("no admitted action or procedure code ranges")
            else:
                diagnostics.append("no direct record containment or exact name anchor")

        output.append(
            ProcedureCodeLink(
                procedure_name=record.name,
                procedure_record_offset=record.offset,
                procedure_record_rule=record.rule,
                procedure_record_confidence=record.confidence,
                record_span_start=span[0] if span is not None else None,
                record_span_end=span[1] if span is not None else None,
                status=status,
                relation=relation,
                candidate_ranges=candidate_ranges,
                name_anchor_offsets=tuple(position for _item, position in anchors),
                diagnostics=tuple(diagnostics),
            )
        )
    return tuple(output)


def procedure_code_links_as_dict(
    links: Sequence[ProcedureCodeLink],
) -> list[dict[str, object]]:
    """Serialize links while retaining range and rule provenance."""
    return [item.as_dict() for item in links]
