"""Decoder for one controlled family: ``ASSIGN variable = non-negative integer literal.`` sequences.

The decoder reads untrusted R-code bytes only. It never executes anything, never reads a source file
and never reads a manifest: every recovered element comes from the bytes through the frozen rules in
:mod:`assign_rules`. Anything outside the proven family returns ``unknown`` with a reason; it never
guesses. What is proven (OpenEdge 12.2, two compile profiles, controlled samples):

- statement count N: the sizes of four verified segment ranges and up to four counters must agree;
- per-statement literal: little-endian int32 in a stack of 32-byte frames whose fixed bytes match;
- per-statement variable: one id byte stored twice per 112-byte record, id = declaration number + 1;
- variable names and procedure names: NUL-terminated identifiers in the trailing string table.

What is *assumed* by the template (not read from the bytes): variables are ``INTEGER NO-UNDO``, the
first procedure only returns, and the last procedure holds the statements. The recompilation check
in :mod:`recon` is what tests those assumptions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import struct

from .assign_rules import RULES
from .opcode_stride import predict_size
from .segments import parse_segments_from_bytes, verified_segment_ranges

MAX_COUNT = 19  # largest N covered by the validated stride rounds
# Smallest N the frozen counters hold for: in the normal profile the fixed:init counters read other
# bytes at N=1 (observed in the retained derivation artifacts), and N=0 has no statements at all.
MIN_COUNT = {"normal": 2, "min-size": 1}
# Every retained compile of the family ends in a non-NUL byte followed by exactly this many NUL bytes
# (178 files per profile: the source path plus padding in the normal profile, the last string-table
# entry's terminator in MIN-SIZE). A different tail means truncation or foreign padding: refuse.
TAIL_NULS = {"normal": 7, "min-size": 1}
EXPECTED_RANGES = {
    "normal": frozenset({"fixed:text", "fixed:debug", "directory:43", "directory:1", "fixed:init"}),
    "min-size": frozenset({"fixed:text", "fixed:debug", "directory:43", "directory:1"}),
}
DECLARED_VARIABLES = 12
STRING_TABLE = re.compile(rb"(?:[A-Za-z_][A-Za-z0-9_\-]*\x00){3,}")
IDENTIFIER_TOKEN = re.compile(rb"(?<=\x00)([A-Za-z_][A-Za-z0-9_\-]{2,})(?=\x00)")
PROC_RECORD = re.compile(rb"\x00PROC ([A-Za-z][A-Za-z0-9_\-]*) ")
UPPER_NAME = re.compile(r"^[A-Z][A-Z0-9_\-]*$")
TABLE_MARKER = "TXS"


@dataclass(frozen=True)
class Provenance:
    """Where a recovered element came from."""

    offset: int
    length: int
    rule: str
    confidence: str


@dataclass(frozen=True)
class Statement:
    variable: str
    variable_number: int
    literal: int
    literal_provenance: Provenance
    target_provenance: Provenance


@dataclass(frozen=True)
class Procedure:
    name: str
    name_source: str  # "case-token" (original letter case found in the file) or "string-table" (upper case only)
    provenance: Provenance


@dataclass(frozen=True)
class DecodedProgram:
    profile: str
    count: int
    variables: tuple[str, ...]
    variable_provenance: Provenance
    procedures: tuple[Procedure, ...]
    statements: tuple[Statement, ...]
    rule_hashes: dict[str, str]
    assumptions: tuple[str, ...] = (
        "line 1 holds one comment whose content is not recoverable (the line-number counters imply the extra line)",
        "variables are INTEGER NO-UNDO",
        "the first procedure contains only RETURN.",
        "the last procedure contains every ASSIGN statement, in order",
    )


@dataclass(frozen=True)
class DecodeResult:
    status: str  # "decoded" | "unknown"
    program: DecodedProgram | None = None
    reason: str = ""
    checks: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if (self.status == "decoded") != (self.program is not None):
            raise ValueError("a decoded result carries exactly one program")


def _unknown(reason: str, **checks: object) -> DecodeResult:
    return DecodeResult("unknown", None, reason, dict(checks))


def _solve_counts(model: dict, size: int, domain: range) -> set[int] | None:
    """Counts N in ``domain`` whose predicted size equals ``size``; None when the model fixes no N."""
    if model["kind"] == "constant":
        return None if size == int(model["anchor_size"]) else set()
    return {count for count in domain if predict_size(model, count) == size}


def _count_candidates(
    rules: dict, ranges: dict[str, tuple[int, int]], data: bytes, domain: range
) -> tuple[set[int], dict[str, object]]:
    candidates: set[int] | None = None
    detail: dict[str, object] = {}
    for range_id, model in sorted(rules["growth"].items()):
        solved = _solve_counts(model, ranges[range_id][1], domain)
        detail[f"size:{range_id}"] = None if solved is None else sorted(solved)
        if solved is not None:
            candidates = solved if candidates is None else candidates & solved
    for counter in rules["counters"]:
        offset, size = ranges[counter["range_id"]]
        position = int(counter["position"])
        value = data[offset + position] if position < size else None
        count = None if value is None else (value - int(counter["c0"])) // int(counter["c1"])
        valid = value is not None and 0 <= (value - int(counter["c0"])) and (value - int(counter["c0"])) % int(counter["c1"]) == 0
        detail[f"counter:{counter['range_id']}@{position}"] = count if valid else None
        solved = {count} if valid and count is not None and count in domain else set()
        candidates = solved if candidates is None else candidates & solved
    return (candidates or set()), detail


def _string_table(data: bytes, start: int) -> tuple[int, list[str]] | None:
    """The identifier run that begins with the table marker, searched after ``start``."""
    for match in STRING_TABLE.finditer(data, start):
        entries = match.group().split(b"\x00")[:-1]
        if entries and entries[0].decode("ascii") == TABLE_MARKER:
            return match.start(), [entry.decode("ascii") for entry in entries]
    return None


def decode_assign_literals(data: bytes) -> DecodeResult:
    """Recover the program of one ``ASSIGN variable = literal.`` sequence from R-code bytes."""
    try:
        ranges = {
            item.range_id: (item.offset, item.size)
            for item in verified_segment_ranges(parse_segments_from_bytes(data))
        }
    except (ValueError, struct.error, IndexError) as error:
        return _unknown(f"segments not admitted: {error}")
    profile = "normal" if "fixed:init" in ranges else "min-size"
    if frozenset(ranges) != EXPECTED_RANGES[profile]:
        return _unknown("verified segment ranges differ from the supported family", ranges=sorted(ranges), profile=profile)
    tail = TAIL_NULS[profile]
    if len(data) <= tail or data[-tail:] != bytes(tail) or data[-tail - 1] == 0:
        return _unknown("file tail does not match the supported family (truncated or padded)", profile=profile, tail_nuls=tail)
    rules = RULES[profile]

    candidates, count_detail = _count_candidates(rules, ranges, data, range(MIN_COUNT[profile], MAX_COUNT + 1))
    if len(candidates) != 1:
        return _unknown("segment sizes and counters do not agree on one statement count", profile=profile, **count_detail)
    count = next(iter(candidates))

    frames = rules["frames"]
    stride = int(frames["stride"])
    lead = int(frames["window_lead"])
    anchor = frames["anchor"]
    if anchor["range_id"] not in ranges:
        return _unknown("frame anchor range missing", profile=profile)
    newest = ranges[anchor["range_id"]][0] + int(anchor["relative_offset"])
    literals: list[tuple[int, int]] = []
    for index in range(1, count + 1):
        position = newest - stride * (count - index)
        start = position - lead
        if start < 0 or start + stride > len(data):
            return _unknown("literal frame outside the file", statement=index, profile=profile)
        for offset, invariant in frames["literal_template"]:
            if data[start + offset] != invariant:
                return _unknown(
                    "literal frame does not match the frozen template",
                    statement=index,
                    offset=offset,
                    observed=data[start + offset],
                    expected=invariant,
                    profile=profile,
                )
        value = struct.unpack_from("<i", data, position)[0]
        if value < 0:
            return _unknown("negative literal is outside the proven domain", statement=index, value=value, profile=profile)
        literals.append((position, value))

    table = _string_table(data, ranges["directory:1"][0] + ranges["directory:1"][1])
    if table is None:
        return _unknown("string table with the TXS marker not found", profile=profile)
    table_start, entries = table
    body = entries[1:]
    split = next((index for index, name in enumerate(body) if UPPER_NAME.fullmatch(name)), len(body))
    variables, upper_procedures = body[:split], body[split:]
    if len(variables) != DECLARED_VARIABLES or len(set(variables)) != len(variables):
        return _unknown("declared variable names do not match the supported family", variables=variables, profile=profile)
    if len(upper_procedures) != 2 or any(UPPER_NAME.fullmatch(name) is None for name in upper_procedures):
        return _unknown("procedure names do not match the supported family", procedures=upper_procedures, profile=profile)
    names_offset = table_start + len(TABLE_MARKER) + 1
    names_length = sum(len(name) + 1 for name in variables)

    targets = rules["targets"]
    target_anchor = targets["anchor"]
    if target_anchor["range_id"] not in ranges:
        return _unknown("target anchor range missing", profile=profile)

    def anchor_base(spec: dict) -> int:
        offset, size = ranges[spec["range_id"]]
        return offset + (size if spec["edge"] == "end" else 0) + int(spec["relative_offset"])

    base = anchor_base(target_anchor)
    for alternative in targets["anchor_alternatives"]:
        if alternative["range_id"] in ranges and anchor_base(alternative) != base:
            return _unknown("alternative target anchors disagree", profile=profile)
    record_stride = int(targets["stride"])
    statements: list[Statement] = []
    for index, (literal_position, value) in enumerate(literals, start=1):
        record = base - record_stride * (count - index)
        ids = []
        for offset in targets["record_offsets"]:
            position = record + int(offset)
            if position < 0 or position >= len(data):
                return _unknown("target record outside the file", statement=index, profile=profile)
            ids.append(data[position])
        if len(set(ids)) != 1:
            return _unknown("the two stored ids of a target record disagree", statement=index, ids=ids, profile=profile)
        number = ids[0] - int(targets["id_constant"])
        if not 1 <= number <= len(variables):
            return _unknown("target id is not a declared variable", statement=index, id=ids[0], profile=profile)
        statements.append(
            Statement(
                variable=variables[number - 1],
                variable_number=number,
                literal=value,
                literal_provenance=Provenance(literal_position, 4, f"stride-rule:{profile}", "verified-rule"),
                target_provenance=Provenance(record, int(targets["record_offsets"][-1]) + 1, f"target-rule:{profile}", "verified-rule"),
            )
        )

    record_case = {name.upper(): name for name in _proc_record_names(data)}
    if record_case and set(record_case) != set(upper_procedures):
        return _unknown("PROC records disagree with the string table", profile=profile)
    tokens = _identifier_tokens(data)
    procedures_found: list[Procedure] = []
    for name in upper_procedures:
        spellings = {token for token in tokens if token != name and token.upper() == name}
        if record_case and record_case[name] not in spellings and record_case[name] != name:
            return _unknown("PROC record spelling is not stored elsewhere in the file", procedure=name, profile=profile)
        if len(spellings) > 1:
            return _unknown("procedure name is stored with conflicting letter case", procedure=name, spellings=sorted(spellings), profile=profile)
        procedures_found.append(
            Procedure(
                next(iter(spellings)) if spellings else name,
                "case-token" if spellings else "string-table",
                Provenance(table_start, len(name), "string-table+case-token", "observed"),
            )
        )
    procedures = tuple(procedures_found)

    program = DecodedProgram(
        profile=profile,
        count=count,
        variables=tuple(variables),
        variable_provenance=Provenance(names_offset, names_length, "string-table", "observed"),
        procedures=procedures,
        statements=tuple(statements),
        rule_hashes={"stride": rules_hash(profile, "stride"), "target": rules_hash(profile, "target")},
    )
    return DecodeResult("decoded", program, checks={"profile": profile, **count_detail})


def _identifier_tokens(data: bytes) -> set[str]:
    """Every NUL-delimited identifier in the file; mixed-case procedure names appear here."""
    return {match.group(1).decode("ascii") for match in IDENTIFIER_TOKEN.finditer(data)}


def _proc_record_names(data: bytes) -> list[str]:
    return [match.group(1).decode("ascii") for match in PROC_RECORD.finditer(data)]


def rules_hash(profile: str, kind: str) -> str:
    return str(RULES[profile][f"{kind}_rule_sha256"])
