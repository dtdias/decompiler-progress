"""Synthetic R-code laid out from the frozen ASSIGN-literal rules (shared by decoder and recon tests)."""

from __future__ import annotations

import os
from pathlib import Path
import struct

from progress_decompiler.assign_rules import RULES
from progress_decompiler.opcode_stride import DECLARED_VARIABLES, predict_size
from progress_decompiler.segments import VerifiedSegmentRange

EVIDENCE = Path(os.environ.get("USERPROFILE", "")) / "Documents" / "progress-r-evidence"
PROCEDURES_UPPER = ("FIXEDEXPERIMENTCONTROL", "STRIDEPROBE")
_REGISTRY: dict[int, dict[str, tuple[int, int]]] = {}
_SERIAL: dict[tuple[str, int], int] = {}


def _geometry(profile: str, count: int) -> dict[str, tuple[int, int]]:
    sizes = {range_id: predict_size(model, count) for range_id, model in RULES[profile]["growth"].items()}
    debug = 912 + sizes["fixed:text"]
    d43 = debug + sizes["fixed:debug"]
    d1 = d43 + sizes["directory:43"]
    end = d1 + sizes["directory:1"]
    ranges = {
        "fixed:text": (912, sizes["fixed:text"]),
        "fixed:debug": (debug, sizes["fixed:debug"]),
        "directory:43": (d43, sizes["directory:43"]),
        "directory:1": (d1, sizes["directory:1"]),
    }
    if profile == "normal":
        ranges["fixed:init"] = (end + 183, sizes["fixed:init"])
    return ranges


def build(
    profile: str,
    statements: list[tuple[int, int]],
    *,
    names: tuple[str, ...] = DECLARED_VARIABLES,
    procedures: tuple[str, ...] = PROCEDURES_UPPER,
    proc_records: tuple[str, ...] = ("StrideProbe", "FixedExperimentControl"),
    case_tokens: tuple[str, ...] | None = ("FixedExperimentControl", "StrideProbe"),
    count: int | None = None,
) -> bytes:
    """Synthetic R-code for ``statements`` = [(declaration number, literal)] laid out by the frozen rules."""
    n = len(statements) if count is None else count
    rules = RULES[profile]
    ranges = _geometry(profile, n)
    serial = _SERIAL.setdefault((profile, n), len(_SERIAL) + 1)  # same geometry -> same length, distinct otherwise
    data = bytearray(30000 + serial)
    for counter in rules["counters"]:
        offset, _size = ranges[counter["range_id"]]
        data[offset + counter["position"]] = counter["c0"] + counter["c1"] * n
    frames = rules["frames"]
    newest = ranges[frames["anchor"]["range_id"]][0] + frames["anchor"]["relative_offset"]
    targets = rules["targets"]
    anchor = targets["anchor"]
    offset, size = ranges[anchor["range_id"]]
    base = offset + (size if anchor["edge"] == "end" else 0) + anchor["relative_offset"]
    for index, (number, literal) in enumerate(statements, start=1):
        position = newest - frames["stride"] * (n - index)
        start = position - frames["window_lead"]
        for template_offset, invariant in frames["literal_template"]:
            data[start + template_offset] = invariant
        data[position : position + 4] = struct.pack("<i", literal)
        record = base - targets["stride"] * (n - index)
        for record_offset in targets["record_offsets"]:
            data[record + record_offset] = number + targets["id_constant"]
    table = b"TXS\x00" + b"".join(name.encode() + b"\x00" for name in names) + b"".join(
        name.encode() + b"\x00" for name in procedures
    )
    d1_end = ranges["directory:1"][0] + ranges["directory:1"][1]
    table_at = ranges["fixed:init"][0] + 228 if profile == "normal" else d1_end + 267
    data[table_at : table_at + len(table)] = table
    if case_tokens:
        tokens = b"".join(b"\x00" + name.encode() + b"\x00" for name in case_tokens)
        where = table_at + len(table) + 40
        data[where : where + len(tokens)] = tokens
    if profile == "normal":
        records = b"".join(f"\x00PROC {name} 1,,\x00".encode() for name in proc_records)
        data[199 : 199 + len(records)] = records
    tail = {"normal": 7, "min-size": 1}[profile]  # the family ends in a non-NUL byte plus exactly this many NULs
    data[-tail - 1 :] = b"P" + bytes(tail)
    _REGISTRY[len(data)] = ranges
    return bytes(data)


def _fake_ranges(data: bytes) -> list[VerifiedSegmentRange]:
    if len(data) not in _REGISTRY:
        raise ValueError("synthetic file not registered")
    return [
        VerifiedSegmentRange(range_id, offset, size, "k", "s", "r", "c")
        for range_id, (offset, size) in _REGISTRY[len(data)].items()
    ]


