"""Bounded byte-pattern research in candidate R-code C and tail regions.

Results are observations/hypotheses only; no candidate is assigned to a
function or interpreted as executable semantics.
"""

from __future__ import annotations

from dataclasses import dataclass

from .header_research import decode_header_table


_TEMPLATE_PREFIX = bytes.fromhex(
    "040125000000200010000000000000000000040400000000"
)
_TEMPLATE_SUFFIX = b"\x00\x00\x00\x00"


@dataclass(frozen=True)
class ByteObservation:
    offset: int
    length: int
    value: bytes
    rule: str
    confidence: str = "hypothesis"


@dataclass(frozen=True)
class FrameResearch:
    regions: tuple[tuple[str, int, int], ...]
    template_candidates: tuple[ByteObservation, ...]
    txs_nul_occurrences: tuple[ByteObservation, ...]
    ascii_strings: tuple[ByteObservation, ...]
    hypotheses: tuple[str, ...] = (
        "Pattern matches are byte-level candidates, not decoded records.",
        "TXS NUL occurrences and ASCII runs have no established semantics.",
        "No observations are associated with functions.",
    )


def research_function_frames(data: bytes) -> FrameResearch:
    """Scan from C, if present, through EOF; preserve absolute offsets."""
    header = decode_header_table(data)
    n = len(data)
    a, b, b_end, c, size_c = header.words[0], header.words[1], header.words[1] + header.words[5], header.words[2], header.words[6]
    regions = [("A", a, b), ("B", b, b_end)]
    if c and size_c:
        regions.append(("C", c, c + size_c))
    regions.append(("tail", header.tail_pointer, n))

    templates: list[ByteObservation] = []
    # In normal profile candidates can precede the tail pointer or cross it.
    start, end = (c if c else header.tail_pointer), n
    width = len(_TEMPLATE_PREFIX) + 4 + len(_TEMPLATE_SUFFIX)
    for offset in range(start, max(start, end - width + 1)):
        if (data[offset:offset + len(_TEMPLATE_PREFIX)] == _TEMPLATE_PREFIX
                and data[offset + len(_TEMPLATE_PREFIX) + 4:offset + width] == _TEMPLATE_SUFFIX):
            templates.append(ByteObservation(offset, width, data[offset:offset + width],
                                             "exact_32_byte_template_hypothesis"))

    txs: list[ByteObservation] = []
    cursor = 0
    while True:
        offset = data.find(b"TXS\x00", cursor)
        if offset < 0:
            break
        txs.append(ByteObservation(offset, 4, data[offset:offset + 4], "TXS_NUL_occurrence"))
        cursor = offset + 1

    strings: list[ByteObservation] = []
    run_start = None
    for offset, byte in enumerate(data + b"\x00"):
        if 0x20 <= byte <= 0x7e:
            if run_start is None:
                run_start = offset
        elif run_start is not None:
            value = data[run_start:offset]
            strings.append(ByteObservation(run_start, len(value), value,
                                           "printable_ASCII_run_hypothesis"))
            run_start = None
    return FrameResearch(tuple(regions), tuple(templates), tuple(txs), tuple(strings))
