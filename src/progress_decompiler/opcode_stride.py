"""Opcode stride experiment: how R-code segments grow with N identical statements.

Hypothesis under test (never assumed): one statement contributes a fixed-width block of ``k``
bytes to one verified segment, with invariant opcode-like bytes and operand bytes that follow the
target variable and the literal. Everything here is controlled-sample byte evidence; nothing is
interpreted as an instruction until a frozen rule survives a disjoint holdout.

All sources are compiled at one fixed source path with one ``PROPATH`` and an isolated process
directory per attempt, so path and metadata are not variables between counts. R-code is never
executed.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re
import tempfile

from . import openedge
from .encoding import write_reconstructed_source
from .samples import _write_manifest, assert_safe_output_directory

STRIDE_FORMAT = "controlled-abl-opcode-stride-matrix-v1"
STRIDE_RESULT_FORMAT = "progress-r-opcode-stride-result-v1"
PROCEDURE_NAME = "StrideProbe"
SOURCE_STEM = "program"
REPEATS = 2
DECLARED_VARIABLES = tuple(f"sampleVal{index:02d}" for index in range(1, 13))
DEFAULT_TARGET = DECLARED_VARIABLES[0]
PHASES = ("derivation", "holdout", "holdout-round2", "holdout-round3", "holdout-target")

_FIXED_CONTROL = (
    "PROCEDURE FixedExperimentControl:\r\n"
    "  RETURN.\r\n"
    "END PROCEDURE.\r\n"
)


SEQUENCE_BASE = 0x01234567
SEQUENCE_STEP = 0x01010101
MODES = ("increment", "literal", "sequence", "spread", "targets")


def sequence_literal(index: int) -> int:
    """Distinct per-statement literal (1-based index) so each one can be located by value."""
    return SEQUENCE_BASE + index * SEQUENCE_STEP


@dataclass(frozen=True)
class StrideCase:
    """One controlled source: ``count`` assignment statements built from one rule.

    - ``increment``: every statement is ``target = target + 1``.
    - ``literal``:   every statement is ``target = literal``.
    - ``sequence``:  statement j is ``target = sequence_literal(j)`` (all literals distinct).
    - ``spread``:    statement j is ``DECLARED_VARIABLES[j-1] = sequence_literal(j)`` (all targets
      and literals distinct); compared with ``sequence`` it isolates the target operand.
    """

    case_id: str
    group: str
    count: int
    target: str
    literal: int | None
    mode: str = "literal"
    targets: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        if self.mode == "targets":
            if len(self.targets) != self.count or any(name not in DECLARED_VARIABLES for name in self.targets):
                raise ValueError("targets mode needs exactly one declared variable per statement")
        elif self.targets:
            raise ValueError("targets are only valid in targets mode")
        if self.mode == "literal" and self.literal is None:
            raise ValueError("literal mode needs a literal")
        if self.mode == "spread" and self.count > len(DECLARED_VARIABLES):
            raise ValueError("spread mode cannot exceed the declared variables")

    @property
    def statements(self) -> tuple[str, ...]:
        rows: list[str] = []
        for index in range(1, self.count + 1):
            if self.mode == "increment":
                rows.append(f"ASSIGN {self.target} = {self.target} + 1.")
            elif self.mode == "literal":
                rows.append(f"ASSIGN {self.target} = {self.literal}.")
            elif self.mode == "sequence":
                rows.append(f"ASSIGN {self.target} = {sequence_literal(index)}.")
            elif self.mode == "targets":
                rows.append(f"ASSIGN {self.targets[index - 1]} = {sequence_literal(index)}.")
            else:
                rows.append(f"ASSIGN {DECLARED_VARIABLES[index - 1]} = {sequence_literal(index)}.")
        return tuple(rows)


def stride_source(case: StrideCase) -> str:
    """Return the CP850 source for one case. Only the statement list varies between cases."""
    declarations = "".join(f"DEFINE VARIABLE {name} AS INTEGER NO-UNDO.\r\n" for name in DECLARED_VARIABLES)
    body = "".join(f"  {statement}\r\n" for statement in case.statements)
    return (
        "/* Opcode stride probe. */\r\n"
        + declarations
        + _FIXED_CONTROL
        + f"PROCEDURE {PROCEDURE_NAME}:\r\n"
        + body
        + "END PROCEDURE.\r\n"
    )


def _count_cases(
    group: str,
    counts: tuple[int, ...],
    literal: int | None,
    *,
    mode: str,
    target: str = DEFAULT_TARGET,
) -> tuple[StrideCase, ...]:
    return tuple(
        StrideCase(f"{group}-n{count}", group, count, target, literal, mode) for count in counts
    )


def _field_case(target: str, literal: int, count: int = 3) -> StrideCase:
    return StrideCase(f"field-{target}-lit{literal}-n{count}", "field", count, target, literal, "literal")


COUNT_INCREMENT = "count-increment"
COUNT_LITERAL = "count-literal"
COUNT_SEQUENCE = "count-sequence"
COUNT_SPREAD = "count-spread"
FIELD = "field"
LITERAL_BASELINE = 7

DERIVATION_COUNT_MAX = 14
HOLDOUT_COUNTS = (16, 17)
HOLDOUT_SPREAD_COUNTS = (10, 11)

DERIVATION_CASES = (
    *_count_cases(COUNT_INCREMENT, tuple(range(0, DERIVATION_COUNT_MAX + 1)), None, mode="increment"),
    # The empty body (n0) is shared: count-increment-n0 is the baseline for every count group.
    *_count_cases(COUNT_LITERAL, tuple(range(1, DERIVATION_COUNT_MAX + 1)), LITERAL_BASELINE, mode="literal"),
    *_count_cases(COUNT_SEQUENCE, tuple(range(1, DERIVATION_COUNT_MAX + 1)), None, mode="sequence"),
    # spread-n1 would equal sequence-n1 (one statement on the first variable), so it starts at two.
    *_count_cases(COUNT_SPREAD, tuple(range(2, 9)), None, mode="spread"),
    *(_field_case(DECLARED_VARIABLES[0], literal) for literal in (1, 255, 256, 23130, 305419896)),
    _field_case(DECLARED_VARIABLES[1], LITERAL_BASELINE),
)

# Holdout: counts beyond everything seen in derivation, literals and a target never used there.
# Non-gating exploratory cases (negative literal, new target, spread ids) are listed in
# EXPLORATORY_CASE_IDS: they are reported but cannot fail the gate.
HOLDOUT_CASES = (
    *_count_cases(COUNT_INCREMENT, HOLDOUT_COUNTS, None, mode="increment"),
    *_count_cases(COUNT_LITERAL, HOLDOUT_COUNTS, LITERAL_BASELINE, mode="literal"),
    *_count_cases(COUNT_SEQUENCE, HOLDOUT_COUNTS, None, mode="sequence"),
    *_count_cases(COUNT_SPREAD, HOLDOUT_SPREAD_COUNTS, None, mode="spread"),
    _field_case(DECLARED_VARIABLES[0], 4660),
    _field_case(DECLARED_VARIABLES[0], 1450744508),
    _field_case(DECLARED_VARIABLES[0], -2),
    _field_case(DECLARED_VARIABLES[11], LITERAL_BASELINE),
)
EXPLORATORY_CASE_IDS = frozenset(
    {
        *(f"{COUNT_SPREAD}-n{count}" for count in HOLDOUT_SPREAD_COUNTS),
        f"field-{DECLARED_VARIABLES[0]}-lit-2-n3",
        f"field-{DECLARED_VARIABLES[11]}-lit7-n3",
    }
)

# Round 2 (declared change, after round 1 failed only its field gate): the field gate must compare
# against a baseline compiled in the same session, and only inside verified segment ranges, because
# the file header carries compile-time metadata (timestamp, checksum-like bytes, a 32-byte digest-like
# block). Fresh literals are used so the round-1 holdout literals are not reused. The anchor repeats
# a derivation source on purpose and is the only case allowed to do so.
ROUND2_ANCHOR_ID = f"{COUNT_LITERAL}-n3"
ROUND2_CASES = (
    StrideCase(ROUND2_ANCHOR_ID, COUNT_LITERAL, 3, DEFAULT_TARGET, LITERAL_BASELINE, "literal"),
    _field_case(DECLARED_VARIABLES[0], 31337),
    _field_case(DECLARED_VARIABLES[0], 2000000011),
    _field_case(DECLARED_VARIABLES[0], 16777216),
)
# Round 3 (declared change, after round 2 passed MIN-SIZE 3/3 and normal 2/3): the field gate keeps
# round 2's rules and additionally ignores range-relative positions that were volatile in ANY
# derivation cell (pointer-like fields whose repeats can agree by chance). Rules are untouched. All
# counts and literals are new: counts 18/19 for the gated groups and three fresh field literals. The
# validator refuses the mask if it ever covers a literal slot. Because this fix follows an observed
# failure, a pass is weaker evidence than a pre-declared one and is reported that way.
ROUND3_COUNTS = (18, 19)
ROUND3_CASES = (
    StrideCase(ROUND2_ANCHOR_ID, COUNT_LITERAL, 3, DEFAULT_TARGET, LITERAL_BASELINE, "literal"),
    *_count_cases(COUNT_INCREMENT, ROUND3_COUNTS, None, mode="increment"),
    *_count_cases(COUNT_LITERAL, ROUND3_COUNTS, LITERAL_BASELINE, mode="literal"),
    *_count_cases(COUNT_SEQUENCE, ROUND3_COUNTS, None, mode="sequence"),
    _field_case(DEFAULT_TARGET, 777777777),
    _field_case(DEFAULT_TARGET, 1000),
    _field_case(DEFAULT_TARGET, 65535),
)
# Target-record holdout: fresh permutations and repeated variables. Variables are named by their
# declaration number (1..12); statement j assigns the distinct literal sequence_literal(j). Nothing
# here appears in derivation (spread only ever used the identity order), and the validator also
# enforces source disjointness from every derivation case.
TARGET_HOLDOUT_PLAN = (
    ("perm-n3", (3, 1, 2)),
    ("ascending-n4", (2, 3, 4, 5)),
    ("perm-n9", (5, 2, 9, 1, 7, 3, 8, 4, 6)),
    ("alternating-n9", (6, 11, 6, 11, 6, 11, 6, 11, 6)),
    ("repeat-n10", (4, 4, 9, 4, 2, 9, 2, 4, 12, 12)),
    ("single-var12-n11", (12,) * 11),
    ("perm-n12", (12, 7, 3, 10, 1, 5, 11, 2, 9, 4, 8, 6)),
)
TARGET_GROUP = "target"
TARGET_HOLDOUT_CASES = tuple(
    StrideCase(
        f"{TARGET_GROUP}-{label}",
        TARGET_GROUP,
        len(order),
        DEFAULT_TARGET,
        None,
        "targets",
        tuple(DECLARED_VARIABLES[index - 1] for index in order),
    )
    for label, order in TARGET_HOLDOUT_PLAN
)

ANCHOR_CASE_IDS = {
    "derivation": frozenset(),
    "holdout": frozenset(),
    "holdout-round2": frozenset({ROUND2_ANCHOR_ID}),
    "holdout-round3": frozenset({ROUND2_ANCHOR_ID}),
    "holdout-target": frozenset(),
}

CASES_BY_PHASE = {
    "derivation": DERIVATION_CASES,
    "holdout": HOLDOUT_CASES,
    "holdout-round2": ROUND2_CASES,
    "holdout-round3": ROUND3_CASES,
    "holdout-target": TARGET_HOLDOUT_CASES,
}
SAME_SESSION_PHASES = frozenset({"holdout-round2", "holdout-round3"})
HOLDOUT_PHASES = frozenset({"holdout", "holdout-round2", "holdout-round3"})


def _source_sha256(source: str) -> str:
    return sha256(source.encode("cp850")).hexdigest()


def write_stride_samples(
    output_directory: Path,
    *,
    corpus_directory: Path = Path("referencias"),
    phase: str = "derivation",
    compile_directory: Path | None = None,
) -> dict[str, object]:
    """Write source snapshots and the manifest for one stride phase."""
    if phase not in PHASES:
        raise ValueError(f"phase must be one of {PHASES}")
    assert_safe_output_directory(output_directory, corpus_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    cases = CASES_BY_PHASE[phase]
    if len({case.case_id for case in cases}) != len(cases):
        raise ValueError("stride case identifiers must be unique")
    entries: list[dict[str, object]] = []
    for case in cases:
        source = stride_source(case)
        snapshot = Path("source-snapshots") / f"{case.case_id}.p"
        write_reconstructed_source(output_directory / snapshot, source)
        entries.append(
            {
                "case_id": case.case_id,
                "group": case.group,
                "count": case.count,
                "mode": case.mode,
                "anchor": case.case_id in ANCHOR_CASE_IDS[phase],
                "targets": list(case.targets),
                "target": case.target,
                "literal": case.literal,
                "statements": list(case.statements),
                "source_snapshot": snapshot.as_posix(),
                "source_sha256": _source_sha256(source),
            }
        )
    manifest = {
        "format": STRIDE_FORMAT,
        "source_encoding": "cp850",
        "claim": "Controlled stride samples; not recovered output.",
        "phase": phase,
        "procedure_name": PROCEDURE_NAME,
        "source_stem": SOURCE_STEM,
        "fixed_control_procedure": "FixedExperimentControl",
        "declared_variables": list(DECLARED_VARIABLES),
        "repeats": REPEATS,
        # Derivation and holdout must compile at the same absolute path so predictions are absolute.
        "compile_source": str((compile_directory or output_directory / "compile").resolve() / f"{SOURCE_STEM}.p"),
        "cases": entries,
    }
    _write_manifest(output_directory, manifest)
    return manifest


def run_stride_matrix(
    output_directory: Path,
    config: openedge.OpenEdgeConfig,
    *,
    compile_mode: str = "normal",
    corpus_directory: Path = Path("referencias"),
    phase: str = "derivation",
    compile_directory: Path | None = None,
) -> dict[str, object]:
    """Compile every stride case twice at one fixed source path and retain the R-code."""
    if compile_mode not in {"normal", "min-size"}:
        raise ValueError("compile_mode must be normal or min-size")
    openedge.validate_openedge_config(config)
    manifest = write_stride_samples(
        output_directory,
        corpus_directory=corpus_directory,
        phase=phase,
        compile_directory=compile_directory,
    )
    driver_source = output_directory / "_compile_driver.p"
    driver_source.write_bytes(openedge.controlled_driver_source(compile_mode).encode("cp850"))
    artifact_root = output_directory / "raw-artifacts"
    artifact_root.mkdir(parents=True, exist_ok=True)
    compile_source = Path(str(manifest["compile_source"]))
    assert_safe_output_directory(compile_source.parent, corpus_directory)
    compile_source.parent.mkdir(parents=True, exist_ok=True)

    cells: dict[str, list[dict[str, object]]] = {}
    accepted = 0
    try:
        with tempfile.TemporaryDirectory(prefix="progress-r-opcode-stride-") as temporary_directory:
            outer = Path(temporary_directory)
            for entry in manifest["cases"]:
                case_id = str(entry["case_id"])
                snapshot_data = (output_directory / str(entry["source_snapshot"])).read_bytes()
                if sha256(snapshot_data).hexdigest() != entry["source_sha256"]:
                    raise ValueError(f"source snapshot SHA-256 mismatch: {case_id}")
                compile_source.write_bytes(snapshot_data)
                cells[case_id] = []
                for repeat in range(1, REPEATS + 1):
                    workdir = outer / case_id / f"repeat-{repeat}"
                    workdir.mkdir(parents=True, exist_ok=True)
                    (workdir / "temp").mkdir(parents=True, exist_ok=True)
                    result = openedge._compile_with_retries(
                        compile_source,
                        driver_source,
                        config,
                        workdir,
                        compiler=openedge._compile_one,
                    )
                    record: dict[str, object] = {
                        "case_id": case_id,
                        "group": entry["group"],
                        "count": entry["count"],
                        "repeat": repeat,
                        "source_sha256": entry["source_sha256"],
                        **{key: value for key, value in result.items() if key != "r_code"},
                    }
                    record["compile_identity"] = openedge._compile_identity(
                        compile_source,
                        driver_source,
                        config,
                        openedge._effective_compile_cwd(result, workdir),
                        compile_mode=compile_mode,
                        flags=openedge.CONTROLLED_COMPILER_FLAGS,
                    )
                    if "r_code" in result:
                        accepted += 1
                        data = result["r_code"].read_bytes()
                        retained_path = artifact_root / case_id / f"repeat-{repeat}" / "program.r"
                        retained = openedge._retain_file(result["r_code"], retained_path, artifact_root)
                        _slices, segment_evidence = openedge._segment_slices(data)
                        record.update(
                            {
                                "r_code_size": len(data),
                                "r_code_sha256": sha256(data).hexdigest(),
                                "artifacts": {
                                    "status": "retained",
                                    "r_code": retained,
                                    "segment_evidence": segment_evidence,
                                },
                            }
                        )
                    else:
                        record["artifacts"] = {"status": "unavailable", "reason": "r-code-not-produced"}
                    cells[case_id].append(record)
    finally:
        driver_source.unlink(missing_ok=True)

    scheduled = len(manifest["cases"]) * REPEATS
    return {
        "format": STRIDE_RESULT_FORMAT,
        "result_class": "metadata",
        "claim": "Stride byte evidence from controlled samples; no opcode interpretation claimed.",
        "openedge": {
            "executable": str(config.executable),
            "executable_sha256": sha256(config.executable.read_bytes()).hexdigest(),
            "dlc": str(config.dlc),
            "wrkdir": str(config.wrkdir),
            "timeout_seconds": config.timeout_seconds,
            "compile_mode": compile_mode,
            "flags": openedge.CONTROLLED_COMPILER_FLAGS,
        },
        "manifest": manifest,
        "cells": cells,
        "execution": {
            "scheduled_slots": scheduled,
            "accepted_observations": accepted,
            "complete": accepted == scheduled,
        },
        "artifact_retention": {
            "status": "enabled",
            "root": artifact_root.name,
            "claim": "Retained R-code and segment evidence are audit artifacts; R-code is never executed.",
        },
    }


# --------------------------------------------------------------------------------------------
# Loading retained artifacts
# --------------------------------------------------------------------------------------------

ANALYSIS_FORMAT = "progress-r-opcode-stride-analysis-v1"
FRAME_WIDTH_CANDIDATES = (16, 24, 32, 48, 64)


@dataclass(frozen=True)
class Cell:
    """One compiled case: repeat-1 file bytes, the bytes that differ between repeats, ranges."""

    case_id: str
    file: bytes
    volatile: frozenset[int]
    ranges: dict[str, tuple[int, int]]  # range_id -> (file offset, size)


def _json_sha256(payload: object) -> str:
    import json

    return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()


def load_cells(report: dict, base_directory: Path) -> tuple[dict[str, Cell], list[str]]:
    """Load every case from retained R-code, verifying size and SHA-256 against the report."""
    from .segments import parse_segments_from_bytes, verified_segment_ranges

    errors: list[str] = []
    cells: dict[str, Cell] = {}
    base = base_directory.resolve()
    for entry in report["manifest"]["cases"]:
        case_id = str(entry["case_id"])
        runs = report["cells"].get(case_id, [])
        if len(runs) != REPEATS:
            errors.append(f"{case_id}: expected {REPEATS} runs, found {len(runs)}")
            continue
        loaded: list[tuple[bytes, dict[str, tuple[int, int]]]] = []
        for run in runs:
            artifacts = run.get("artifacts", {})
            if artifacts.get("status") != "retained":
                errors.append(f"{case_id}: repeat {run.get('repeat')} has no retained R-code")
                break
            retained = artifacts["r_code"]
            path = (base / str(retained["path"])).resolve()
            if base not in path.parents:
                errors.append(f"{case_id}: retained path escapes the artifact root")
                break
            try:
                data = path.read_bytes()
            except OSError as error:
                errors.append(f"{case_id}: retained R-code unreadable: {error}")
                break
            if len(data) != retained["size"] or sha256(data).hexdigest() != retained["sha256"]:
                errors.append(f"{case_id}: retained R-code does not match its recorded size/SHA-256")
                break
            if run.get("source_sha256") != entry["source_sha256"]:
                errors.append(f"{case_id}: run source hash differs from the manifest")
                break
            try:
                ranges = {
                    item.range_id: (item.offset, item.size)
                    for item in verified_segment_ranges(parse_segments_from_bytes(data))
                }
            except ValueError as error:
                errors.append(f"{case_id}: segment ranges not admitted: {error}")
                break
            loaded.append((data, ranges))
        else:
            (first, first_ranges), (second, second_ranges) = loaded
            if len(first) != len(second) or first_ranges != second_ranges:
                errors.append(f"{case_id}: repeats disagree on size or segment ranges")
                continue
            volatile = frozenset(index for index in range(len(first)) if first[index] != second[index])
            cells[case_id] = Cell(case_id, first, volatile, first_ranges)
    return cells, errors


def le32(value: int) -> bytes:
    return (value & 0xFFFFFFFF).to_bytes(4, "little")


def find_all(data: bytes, pattern: bytes, volatile: frozenset[int]) -> list[int]:
    """Offsets where ``pattern`` occurs and no byte of it is repeat-volatile."""
    hits: list[int] = []
    start = 0
    while True:
        index = data.find(pattern, start)
        if index < 0:
            return hits
        if not any(position in volatile for position in range(index, index + len(pattern))):
            hits.append(index)
        start = index + 1


# --------------------------------------------------------------------------------------------
# Segment growth model
# --------------------------------------------------------------------------------------------


def fit_growth(sizes: dict[int, int]) -> dict[str, object]:
    """Fit size(N): exactly linear, or periodic in its steps. Anything else is reported, not guessed."""
    counts = sorted(sizes)
    if len(counts) < 4 or any(b - a != 1 for a, b in zip(counts, counts[1:])):
        return {"kind": "insufficient", "reason": "need at least four consecutive counts"}
    steps = [sizes[b] - sizes[a] for a, b in zip(counts, counts[1:])]  # steps[i] enters counts[i + 1]
    if len(set(steps)) == 1:
        return {
            "kind": "constant" if steps[0] == 0 else "linear",
            "step": steps[0],
            "anchor_count": counts[0],
            "anchor_size": sizes[counts[0]],
        }
    for period in (2, 3, 4):
        for start in range(0, len(steps) - 2 * period + 1):
            if all(steps[i] == steps[i - period] for i in range(start + period, len(steps))):
                return {
                    "kind": "periodic",
                    "period": period,
                    "from_count": counts[start + 1],
                    "pattern": steps[start : start + period],
                    "anchor_count": counts[start],
                    "anchor_size": sizes[counts[start]],
                }
    return {"kind": "irregular", "steps": steps, "from_count": counts[1]}


def predict_size(model: dict[str, object], count: int) -> int | None:
    kind = model["kind"]
    if kind in {"constant", "linear"}:
        return int(model["anchor_size"]) + int(model["step"]) * (count - int(model["anchor_count"]))
    if kind == "periodic":
        anchor = int(model["anchor_count"])
        if count < anchor:
            return None
        pattern = list(model["pattern"])
        origin = int(model["from_count"])
        total = int(model["anchor_size"])
        for index in range(anchor + 1, count + 1):
            total += pattern[(index - origin) % len(pattern)]
        return total
    return None


# --------------------------------------------------------------------------------------------
# Derivation analysis
# --------------------------------------------------------------------------------------------


def _entries(report: dict) -> dict[str, dict]:
    return {str(entry["case_id"]): entry for entry in report["manifest"]["cases"]}


def _group_cells(entries: dict[str, dict], cells: dict[str, Cell], group: str) -> dict[int, tuple[dict, Cell]]:
    found: dict[int, tuple[dict, Cell]] = {}
    for case_id, entry in entries.items():
        if entry["group"] == group and case_id in cells:
            found[int(entry["count"])] = (entry, cells[case_id])
    if group != COUNT_INCREMENT:
        baseline = f"{COUNT_INCREMENT}-n0"
        if baseline in cells and baseline in entries:
            found[0] = (entries[baseline], cells[baseline])  # the shared empty body
    return found


def analyze_growth(entries: dict[str, dict], cells: dict[str, Cell]) -> dict[str, object]:
    growth: dict[str, dict[str, object]] = {}
    for group in (COUNT_INCREMENT, COUNT_LITERAL, COUNT_SEQUENCE):
        by_count = _group_cells(entries, cells, group)
        range_ids = sorted({range_id for _entry, cell in by_count.values() for range_id in cell.ranges})
        models: dict[str, object] = {}
        for range_id in (*range_ids, "file"):
            sizes = {
                count: (len(cell.file) if range_id == "file" else cell.ranges[range_id][1])
                for count, (_entry, cell) in by_count.items()
                if range_id == "file" or range_id in cell.ranges
            }
            models[range_id] = {"sizes": {str(k): v for k, v in sorted(sizes.items())}, **fit_growth(sizes)}
        growth[group] = models
    return growth


def _literal_hits(entry: dict, cell: Cell) -> list[tuple[int, int, list[int]]]:
    """(statement index, age t, file offsets) for every statement of a sequence/literal case."""
    count = int(entry["count"])
    rows: list[tuple[int, int, list[int]]] = []
    for index in range(1, count + 1):
        literal = sequence_literal(index) if entry["mode"] == "sequence" else int(entry["literal"])
        rows.append((index, count - index, find_all(cell.file, le32(literal), cell.volatile)))
    return rows


def _containing_range(cell: Cell, position: int) -> tuple[str, int] | None:
    for range_id, (offset, size) in cell.ranges.items():
        if offset <= position < offset + size:
            return range_id, position - offset
    return None


def analyze_frames(entries: dict[str, dict], cells: dict[str, Cell]) -> dict[str, object]:
    """Locate each distinct literal and test for one contiguous, fixed-stride frame stack."""
    observations: list[dict[str, object]] = []
    anchors: dict[tuple[str, int], list[int]] = {}
    strides: set[int] = set()
    problems: list[str] = []
    for count, (entry, cell) in sorted(_group_cells(entries, cells, COUNT_SEQUENCE).items()):
        if count < 2:
            continue
        rows = _literal_hits(entry, cell)
        unique = [(index, age, hits[0]) for index, age, hits in rows if len(hits) == 1]
        if len(unique) != len(rows):
            problems.append(f"{entry['case_id']}: {len(rows) - len(unique)} literal(s) not located exactly once")
        newest = next((position for _index, age, position in unique if age == 0), None)
        if newest is None:
            continue
        for index, age, position in unique:
            if age:
                strides.add((newest - position) // age if (newest - position) % age == 0 else -1)
        located = _containing_range(cell, newest)
        if located is not None:
            anchors.setdefault(located, []).append(count)
        observations.append(
            {"case_id": entry["case_id"], "count": count, "positions_by_age": {str(age): pos for _i, age, pos in unique}}
        )
    if len(strides) != 1 or -1 in strides or not anchors or len(anchors) != 1:
        return {
            "status": "inconclusive",
            "reason": "no single contiguous stride/anchor explains every located literal",
            "strides": sorted(strides),
            "anchors": {f"{key[0]}@{key[1]}": value for key, value in anchors.items()},
            "problems": problems,
            "observations": observations,
        }
    (range_id, relative), supported = next(iter(anchors.items()))
    return {
        "status": "observed" if not problems else "partial",
        "stride": next(iter(strides)),
        "anchor": {"range_id": range_id, "relative_offset": relative, "supported_counts": sorted(supported)},
        "contiguous_in_file_coordinates": True,
        "literal": {"width": 4, "endian": "little", "signed": True},
        "problems": problems,
        "observations": observations,
    }


def _frame_windows(cell: Cell, count: int, anchor_range: str, relative: int, stride: int, lead: int) -> list[tuple[int, int]]:
    """(age, window start in file) for each statement of a count-N case, per the anchored stack."""
    if anchor_range not in cell.ranges:
        return []
    newest = cell.ranges[anchor_range][0] + relative
    windows = []
    for age in range(count):
        start = newest - stride * age - lead
        if start >= 0 and start + stride <= len(cell.file):
            windows.append((age, start))
    return windows


def analyze_templates(
    entries: dict[str, dict], cells: dict[str, Cell], frames: dict[str, object]
) -> dict[str, object]:
    """Per statement kind, which of the stride's bytes never change: opcode-like candidates."""
    if frames.get("status") not in {"observed", "partial"}:
        return {"status": "unavailable", "reason": "frame stack not established"}
    stride = int(frames["stride"])
    anchor = frames["anchor"]
    lead = stride // 2 - 1  # the literal sits at window offset 15 for the 32-byte stride
    templates: dict[str, object] = {}
    for kind, groups in (("literal-assign", (COUNT_SEQUENCE, COUNT_LITERAL)), ("increment-assign", (COUNT_INCREMENT,))):
        seen: list[set[int]] = [set() for _ in range(stride)]
        windows_used = 0
        for group in groups:
            for count, (_entry, cell) in _group_cells(entries, cells, group).items():
                for _age, start in _frame_windows(cell, count, anchor["range_id"], anchor["relative_offset"], stride, lead):
                    windows_used += 1
                    for offset in range(stride):
                        if start + offset not in cell.volatile:
                            seen[offset].add(cell.file[start + offset])
        templates[kind] = {
            "windows": windows_used,
            "bytes": [
                {"offset": offset, "invariant": next(iter(values))} if len(values) == 1 else {"offset": offset, "invariant": None}
                for offset, values in enumerate(seen)
            ],
        }
    literal_bytes = [lead + index for index in range(4)]
    discriminating = [
        offset
        for offset in range(stride)
        if offset not in literal_bytes
        and templates["literal-assign"]["bytes"][offset]["invariant"] is not None
        and templates["increment-assign"]["bytes"][offset]["invariant"] is not None
        and templates["literal-assign"]["bytes"][offset]["invariant"] != templates["increment-assign"]["bytes"][offset]["invariant"]
    ]
    return {
        "status": "observed",
        "window_lead": lead,
        "literal_window_offsets": literal_bytes,
        "kinds": templates,
        "discriminating_offsets": discriminating,
    }


def analyze_counters(
    entries: dict[str, dict], cells: dict[str, Cell], frames: dict[str, object]
) -> list[dict[str, object]]:
    """Single bytes outside the frame stack whose value is exactly affine in N."""
    if frames.get("status") not in {"observed", "partial"}:
        return []
    stride = int(frames["stride"])
    anchor = frames["anchor"]
    lead = stride // 2 - 1
    by_count = _group_cells(entries, cells, COUNT_SEQUENCE)
    usable = {count: pair for count, pair in by_count.items() if count >= 2}
    if len(usable) < 4:
        return []
    counters: list[dict[str, object]] = []
    for range_id in sorted({rid for _e, cell in usable.values() for rid in cell.ranges}):
        if any(range_id not in cell.ranges for _e, cell in usable.values()):
            continue
        smallest = min(cell.ranges[range_id][1] for _e, cell in usable.values())
        counts = sorted(usable)
        for position in range(smallest):
            values: list[int] = []
            for count in counts:
                _entry, cell = usable[count]
                file_position = cell.ranges[range_id][0] + position
                inside_frame = any(
                    start <= file_position < start + stride
                    for _age, start in _frame_windows(cell, count, anchor["range_id"], anchor["relative_offset"], stride, lead)
                )
                if file_position in cell.volatile or inside_frame:
                    break
                values.append(cell.file[file_position])
            else:
                if len(set(values)) > 1:
                    slope = values[1] - values[0]
                    c0 = values[0] - slope * counts[0]
                    if slope and all(value == c0 + slope * count for value, count in zip(values, counts)):
                        counters.append(
                            {"range_id": range_id, "position": position, "c0": c0, "c1": slope, "counts": counts}
                        )
    return counters


def analyze_digest_like(entries: dict[str, dict], cells: dict[str, Cell]) -> list[dict[str, object]]:
    """Spans of one range that differ between nearly every distinct source (high-entropy, stable per source)."""
    spans: list[dict[str, object]] = []
    case_ids = sorted(cells)
    if len(case_ids) < 8:
        return spans
    for range_id in sorted({rid for cell in cells.values() for rid in cell.ranges}):
        members = [cells[c] for c in case_ids if range_id in cells[c].ranges]
        smallest = min(cell.ranges[range_id][1] for cell in members)
        flagged: list[int] = []
        for position in range(smallest):
            values = {
                cell.file[cell.ranges[range_id][0] + position]
                for cell in members
                if cell.ranges[range_id][0] + position not in cell.volatile
            }
            if len(values) >= 0.7 * len(members):
                flagged.append(position)
        start = None
        previous = None
        for position in (*flagged, None):
            if start is None and position is not None:
                start = previous = position
            elif position is not None and previous is not None and position == previous + 1:
                previous = position
            else:
                if start is not None and previous is not None and previous - start + 1 >= 8:
                    spans.append({"range_id": range_id, "start": start, "length": previous - start + 1})
                start = previous = position
    return spans


def analyze_target_ids(entries: dict[str, dict], cells: dict[str, Cell]) -> dict[str, object]:
    """Exploratory: where does the target variable id live? (spread vs sequence at the same count)."""
    observations = []
    for count in sorted({int(e["count"]) for e in entries.values() if e["group"] == COUNT_SPREAD}):
        spread = cells.get(f"{COUNT_SPREAD}-n{count}")
        sequence = cells.get(f"{COUNT_SEQUENCE}-n{count}")
        if spread is None or sequence is None or len(spread.file) != len(sequence.file):
            continue
        differing = []
        for position in range(len(spread.file)):
            if position in spread.volatile or position in sequence.volatile:
                continue
            if spread.file[position] != sequence.file[position]:
                located = _containing_range(spread, position)
                differing.append(
                    {
                        "file_offset": position,
                        "range": located[0] if located else None,
                        "relative_offset": located[1] if located else None,
                        "sequence": sequence.file[position],
                        "spread": spread.file[position],
                    }
                )
        observations.append({"count": count, "differences": differing})
    return {
        "status": "exploratory",
        "claim": "Positions where the target id appears; spread statement j targets variable j (id = j + 1). Not a rule.",
        "observations": observations,
    }


def analyze_stride(report: dict, base_directory: Path) -> dict[str, object]:
    """Analyze a derivation report and its retained R-code. Never executes R-code."""
    if report.get("format") != STRIDE_RESULT_FORMAT or report["manifest"].get("phase") != "derivation":
        raise ValueError("a derivation stride report is required")
    cells, errors = load_cells(report, base_directory)
    entries = _entries(report)
    result: dict[str, object] = {
        "format": ANALYSIS_FORMAT,
        "result_class": "metadata",
        "claim": "Byte-level evidence from controlled samples; no instruction semantics claimed.",
        "phase": "derivation",
        "openedge": report["openedge"],
        "compile_source": report["manifest"]["compile_source"],
        "loaded_cases": len(cells),
        "expected_cases": len(entries),
        "errors": errors,
    }
    if errors or len(cells) != len(entries) or not report["execution"]["complete"]:
        result["status"] = "inconclusive"
        return result
    frames = analyze_frames(entries, cells)
    result.update(
        {
            "status": "complete" if frames.get("status") == "observed" else "inconclusive",
            "growth": analyze_growth(entries, cells),
            "frames": frames,
            "templates": analyze_templates(entries, cells, frames),
            "counters": analyze_counters(entries, cells, frames),
            "digest_like_spans": analyze_digest_like(entries, cells),
            "target_ids": analyze_target_ids(entries, cells),
        }
    )
    return result


# --------------------------------------------------------------------------------------------
# Rule freeze and holdout validation
# --------------------------------------------------------------------------------------------

RULE_FORMAT = "progress-r-opcode-stride-rule-v1"
VALIDATION_FORMAT = "progress-r-opcode-stride-validation-v1"
GATED_GROUPS = (COUNT_INCREMENT, COUNT_LITERAL, COUNT_SEQUENCE)
LITERAL_GROUPS = (COUNT_LITERAL, COUNT_SEQUENCE)


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def freeze_stride_rule(analysis: dict, *, analysis_sha256: str, report_sha256: str) -> dict[str, object]:
    """Reduce a derivation analysis to the falsifiable rule that the holdout will test."""
    if analysis.get("format") != ANALYSIS_FORMAT or analysis.get("status") != "complete":
        raise ValueError("a complete derivation analysis is required to freeze a rule")
    frames = analysis["frames"]
    templates = analysis["templates"]
    if frames.get("status") != "observed" or templates.get("status") != "observed":
        raise ValueError("frame stack and templates must be observed before freezing")
    growth: dict[str, dict[str, object]] = {}
    for group in GATED_GROUPS:
        growth[group] = {
            range_id: {key: value for key, value in model.items() if key != "sizes"}
            for range_id, model in analysis["growth"][group].items()
            if model["kind"] in {"constant", "linear", "periodic"}
        }
    literal_template = templates["kinds"]["literal-assign"]["bytes"]
    return {
        "format": RULE_FORMAT,
        "result_class": "metadata",
        "claim": (
            "Frozen byte-layout rule for N consecutive `ASSIGN variable = integer literal` statements "
            "in one compile profile. Not a general decoder; no semantics beyond the observed bytes."
        ),
        "profile": {
            "compile_mode": analysis["openedge"]["compile_mode"],
            "compiler_sha256": analysis["openedge"]["executable_sha256"],
            "flags": analysis["openedge"]["flags"],
            "compile_source": analysis["compile_source"],
        },
        "derivation": {
            "analysis_sha256": analysis_sha256,
            "report_sha256": report_sha256,
            "cases": analysis["loaded_cases"],
        },
        "growth": growth,
        "frames": {
            "stride": frames["stride"],
            "anchor": {"range_id": frames["anchor"]["range_id"], "relative_offset": frames["anchor"]["relative_offset"]},
            "literal": frames["literal"],
            "window_lead": templates["window_lead"],
            "literal_template": [item for item in literal_template if item["invariant"] is not None],
            "literal_window_offsets": templates["literal_window_offsets"],
        },
        "counters": [
            {key: item[key] for key in ("range_id", "position", "c0", "c1")} for item in analysis["counters"]
        ],
        "exploratory_case_ids": sorted(EXPLORATORY_CASE_IDS),
        "gate": "every non-exploratory holdout item must match exactly",
    }


def _newest_frame(cell: Cell, rule: dict) -> int | None:
    anchor = rule["frames"]["anchor"]
    if anchor["range_id"] not in cell.ranges:
        return None
    return cell.ranges[anchor["range_id"]][0] + int(anchor["relative_offset"])


def _item(item_id: str, status: str, **detail: object) -> dict[str, object]:
    return {"item": item_id, "status": status, **detail}


def _growth_items(rule: dict, entry: dict, cell: Cell) -> list[dict[str, object]]:
    items = []
    group = entry["group"]
    for range_id, model in rule["growth"].get(group, {}).items():
        predicted = predict_size(model, int(entry["count"]))
        observed = len(cell.file) if range_id == "file" else cell.ranges.get(range_id, (0, None))[1]
        status = "pass" if predicted is not None and observed == predicted else "fail"
        items.append(
            _item(f"growth:{entry['case_id']}:{range_id}", status, predicted=predicted, observed=observed, model=model["kind"])
        )
    return items


def _frame_item(rule: dict, entry: dict, cell: Cell) -> dict[str, object]:
    stride = int(rule["frames"]["stride"])
    newest = _newest_frame(cell, rule)
    item_id = f"frames:{entry['case_id']}"
    if newest is None:
        return _item(item_id, "fail", reason="anchor range missing in holdout R-code")
    count = int(entry["count"])
    wrong: list[dict[str, object]] = []
    skipped = 0
    for index in range(1, count + 1):
        literal = sequence_literal(index) if entry["mode"] == "sequence" else int(entry["literal"])
        position = newest - stride * (count - index)
        window = range(position, position + 4)
        if position < 0 or position + 4 > len(cell.file):
            wrong.append({"statement": index, "position": position, "reason": "outside file"})
        elif any(offset in cell.volatile for offset in window):
            skipped += 1
        elif cell.file[position : position + 4] != le32(literal):
            wrong.append({"statement": index, "position": position, "observed": cell.file[position : position + 4].hex(), "expected": le32(literal).hex()})
    return _item(item_id, "fail" if wrong else "pass", statements=count, skipped_volatile=skipped, mismatches=wrong[:5])


def _template_item(rule: dict, entry: dict, cell: Cell) -> dict[str, object]:
    stride = int(rule["frames"]["stride"])
    lead = int(rule["frames"]["window_lead"])
    newest = _newest_frame(cell, rule)
    item_id = f"template:{entry['case_id']}"
    if newest is None:
        return _item(item_id, "fail", reason="anchor range missing in holdout R-code")
    wrong: list[dict[str, object]] = []
    checked = 0
    for age in range(int(entry["count"])):
        start = newest - stride * age - lead
        if start < 0 or start + stride > len(cell.file):
            wrong.append({"age": age, "reason": "window outside file"})
            continue
        for template in rule["frames"]["literal_template"]:
            position = start + int(template["offset"])
            if position in cell.volatile:
                continue
            checked += 1
            if cell.file[position] != template["invariant"]:
                wrong.append({"age": age, "offset": template["offset"], "observed": cell.file[position], "expected": template["invariant"]})
    return _item(item_id, "fail" if wrong else "pass", bytes_checked=checked, mismatches=wrong[:5])


def _counter_items(rule: dict, entry: dict, cell: Cell) -> list[dict[str, object]]:
    items = []
    count = int(entry["count"])
    for counter in rule["counters"]:
        item_id = f"counter:{entry['case_id']}:{counter['range_id']}@{counter['position']}"
        if counter["range_id"] not in cell.ranges:
            items.append(_item(item_id, "fail", reason="range missing"))
            continue
        position = cell.ranges[counter["range_id"]][0] + int(counter["position"])
        expected = int(counter["c0"]) + int(counter["c1"]) * count
        observed = cell.file[position] if position < len(cell.file) and position not in cell.volatile else None
        items.append(_item(item_id, "pass" if observed == expected else "fail", expected=expected, observed=observed))
    return items


def _inside_ranges(cell: Cell, position: int) -> bool:
    return _containing_range(cell, position) is not None


def derivation_volatile_mask(derivation: dict[str, Cell]) -> frozenset[tuple[str, int]]:
    """Range-relative positions that differed between the two repeats of ANY derivation case."""
    mask: set[tuple[str, int]] = set()
    for cell in derivation.values():
        for position in cell.volatile:
            located = _containing_range(cell, position)
            if located is not None:
                mask.add(located)
    return frozenset(mask)


def _masked(cell: Cell, position: int, mask: frozenset[tuple[str, int]]) -> bool:
    return _containing_range(cell, position) in mask


def _field_item(
    rule: dict,
    entry: dict,
    cell: Cell,
    baseline: Cell,
    *,
    ranges_only: bool = False,
    mask: frozenset[tuple[str, int]] | None = None,
) -> dict[str, object]:
    """New literal: only the literal slots may differ from the lit7 baseline.

    ``ranges_only`` restricts the comparison to bytes inside verified segment ranges of both cells
    (round 2); round 1 compared the whole file against a baseline from another compile session.
    """
    stride = int(rule["frames"]["stride"])
    newest = _newest_frame(cell, rule)
    base_newest = _newest_frame(baseline, rule)
    item_id = f"field:{entry['case_id']}"
    if newest is None or base_newest is None or len(cell.file) != len(baseline.file):
        return _item(item_id, "fail", reason="layout differs from the derivation baseline")
    count = int(entry["count"])
    literal = int(entry["literal"])
    slots = [newest - stride * age for age in range(count)]
    expected_changes = {
        slot + offset
        for slot in slots
        for offset in range(4)
        if le32(literal)[offset] != le32(LITERAL_BASELINE)[offset]
    }
    if mask:
        # A mask is only admissible if it can never hide a literal slot: otherwise a wrong literal
        # could pass. Checked per case, on every slot byte, in both cells.
        covered = [
            slot + offset
            for slot in slots
            for offset in range(4)
            if _masked(cell, slot + offset, mask) or _masked(baseline, slot + offset, mask)
        ]
        if covered:
            return _item(item_id, "fail", reason="derivation-volatile mask covers a literal slot", covered=covered[:10])
    observed_changes = {
        position
        for position in range(len(cell.file))
        if cell.file[position] != baseline.file[position]
        and position not in cell.volatile
        and position not in baseline.volatile
        and (not ranges_only or (_inside_ranges(cell, position) and _inside_ranges(baseline, position)))
        and not (mask and (_masked(cell, position, mask) or _masked(baseline, position, mask)))
    }
    slot_ok = all(cell.file[slot : slot + 4] == le32(literal) for slot in slots)
    status = "pass" if slot_ok and observed_changes == expected_changes else "fail"
    scope = "verified-ranges" if ranges_only else "whole-file"
    if mask:
        scope += "+derivation-volatile-mask"
    return _item(
        item_id,
        status,
        literal=literal,
        scope=scope,
        mask_positions=len(mask) if mask else 0,
        slot_encoding_ok=slot_ok,
        unexpected_changes=sorted(observed_changes - expected_changes)[:10],
        missing_changes=sorted(expected_changes - observed_changes)[:10],
    )


def _exploratory_items(rule: dict, entries: dict[str, dict], cells: dict[str, Cell], derivation: dict[str, Cell]) -> list[dict[str, object]]:
    """Reported, never gating: literal -2, a new target variable, and the spread target ids."""
    items = []
    for case_id in rule["exploratory_case_ids"]:
        if case_id not in cells:
            continue
        entry, cell = entries[case_id], cells[case_id]
        if entry["group"] == COUNT_SPREAD:
            reference = derivation.get(f"{COUNT_SEQUENCE}-n{entry['count']}")
        else:
            reference = derivation.get(f"{COUNT_LITERAL}-n{entry['count']}")
        if reference is None or len(reference.file) != len(cell.file):
            items.append(_item(f"exploratory:{case_id}", "reported", reason="no same-layout derivation reference"))
            continue
        differences = [
            {"file_offset": position, "range": (_containing_range(cell, position) or (None, None))[0], "reference": reference.file[position], "observed": cell.file[position]}
            for position in range(len(cell.file))
            if cell.file[position] != reference.file[position]
            and position not in cell.volatile
            and position not in reference.volatile
        ]
        extra: dict[str, object] = {}
        if entry["mode"] == "literal" and entry["literal"] is not None:
            newest = _newest_frame(cell, rule)
            stride = int(rule["frames"]["stride"])
            if newest is not None:
                extra["literal_slots_match"] = all(
                    cell.file[newest - stride * age : newest - stride * age + 4] == le32(int(entry["literal"]))
                    for age in range(int(entry["count"]))
                )
        items.append(_item(f"exploratory:{case_id}", "reported", differences=differences[:40], difference_count=len(differences), **extra))
    return items


def validate_stride_holdout(
    rule_path: Path,
    derivation_report_path: Path,
    derivation_directory: Path,
    holdout_report_path: Path,
    holdout_directory: Path,
    *,
    rule_sha256: str | None = None,
) -> dict[str, object]:
    """Test a frozen rule against a disjoint holdout. Everything not provable stays inconclusive."""
    import json

    result: dict[str, object] = {
        "format": VALIDATION_FORMAT,
        "result_class": "metadata",
        "claim": "Holdout validation of a byte-layout rule; no decoder or semantics claimed.",
        "rule_sha256": file_sha256(rule_path),
        "items": [],
        "errors": [],
    }
    errors: list[str] = result["errors"]  # type: ignore[assignment]

    def inconclusive(message: str) -> dict[str, object]:
        errors.append(message)
        result["status"] = "inconclusive"
        return result

    if rule_sha256 is not None and result["rule_sha256"] != rule_sha256.lower():
        return inconclusive("rule file SHA-256 differs from the frozen value")
    rule = json.loads(rule_path.read_text(encoding="utf-8"))
    derivation_report = json.loads(derivation_report_path.read_text(encoding="utf-8"))
    holdout_report = json.loads(holdout_report_path.read_text(encoding="utf-8"))
    if rule.get("format") != RULE_FORMAT:
        return inconclusive("not a stride rule")
    if file_sha256(derivation_report_path) != rule["derivation"]["report_sha256"]:
        return inconclusive("derivation report differs from the one the rule was frozen from")
    phase = holdout_report.get("manifest", {}).get("phase")
    if holdout_report.get("format") != STRIDE_RESULT_FORMAT or phase not in HOLDOUT_PHASES:
        return inconclusive("a holdout stride report is required")
    result["phase"] = phase
    profile = rule["profile"]
    holdout_openedge = holdout_report["openedge"]
    if (
        holdout_openedge["compile_mode"] != profile["compile_mode"]
        or holdout_openedge["executable_sha256"] != profile["compiler_sha256"]
        or holdout_openedge["flags"] != profile["flags"]
        or holdout_report["manifest"]["compile_source"] != profile["compile_source"]
    ):
        return inconclusive("holdout compile profile or source path differs from the frozen profile")
    derivation_ids = {e["source_sha256"] for e in derivation_report["manifest"]["cases"]}
    if any(
        e["source_sha256"] in derivation_ids and not e.get("anchor")
        for e in holdout_report["manifest"]["cases"]
    ):
        return inconclusive("holdout reuses a derivation source outside its declared anchor")
    anchors = [e for e in holdout_report["manifest"]["cases"] if e.get("anchor")]
    if any(e["source_sha256"] not in derivation_ids for e in anchors):
        return inconclusive("an anchor does not repeat a derivation source")

    holdout_cells, holdout_errors = load_cells(holdout_report, holdout_directory)
    derivation_cells, derivation_errors = load_cells(derivation_report, derivation_directory)
    errors.extend(holdout_errors + derivation_errors)
    entries = _entries(holdout_report)
    if errors or len(holdout_cells) != len(entries) or not holdout_report["execution"]["complete"]:
        return inconclusive("holdout or derivation artifacts are incomplete or unverifiable")

    exploratory = set(rule["exploratory_case_ids"])
    items: list[dict[str, object]] = []
    same_session = phase in SAME_SESSION_PHASES
    mask = derivation_volatile_mask(derivation_cells) if phase == "holdout-round3" else None
    # Rounds 2 and 3 compare against the same-session anchor; round 1 used the derivation cell.
    baseline = holdout_cells.get(ROUND2_ANCHOR_ID) if same_session else derivation_cells.get(f"{COUNT_LITERAL}-n3")
    for case_id, entry in entries.items():
        if case_id in exploratory or entry.get("anchor"):
            continue
        cell = holdout_cells[case_id]
        if entry["group"] in GATED_GROUPS:
            items.extend(_growth_items(rule, entry, cell))
        if entry["group"] in LITERAL_GROUPS:
            items.append(_frame_item(rule, entry, cell))
            items.append(_template_item(rule, entry, cell))
        if entry["group"] == COUNT_SEQUENCE:
            items.extend(_counter_items(rule, entry, cell))
        if entry["group"] == FIELD:
            if baseline is None:
                return inconclusive("the lit7 baseline for the field gate is missing")
            items.append(_field_item(rule, entry, cell, baseline, ranges_only=same_session, mask=mask))
    exploratory_items = _exploratory_items(rule, entries, holdout_cells, derivation_cells)
    failed = [item for item in items if item["status"] != "pass"]
    result.update(
        {
            "status": "fail" if failed else ("pass" if items else "inconclusive"),
            "gated_items": len(items),
            "failed_items": len(failed),
            "items": items,
            "exploratory": exploratory_items,
        }
    )
    return result


# --------------------------------------------------------------------------------------------
# Target-record stack (which variable does each statement assign?)
# --------------------------------------------------------------------------------------------

TARGET_ANALYSIS_FORMAT = "progress-r-opcode-target-analysis-v1"
TARGET_RULE_FORMAT = "progress-r-opcode-target-rule-v1"
TARGET_VALIDATION_FORMAT = "progress-r-opcode-target-validation-v1"
_STATEMENT = re.compile(r"^ASSIGN sampleVal(\d{2}) = -?\d+\.$")
STRIDE_SEARCH = range(8, 257)
OFFSET_SEARCH = range(1, 129)


def statement_variable_numbers(statements: list[str]) -> list[int] | None:
    """Declaration numbers (1..12) of each `ASSIGN sampleValNN = literal.`; None for any other form."""
    numbers = []
    for statement in statements:
        match = _STATEMENT.match(statement)
        if match is None:
            return None
        numbers.append(int(match.group(1)))
    return numbers


def _edges(cell: Cell) -> dict[tuple[str, str], int]:
    edges: dict[tuple[str, str], int] = {}
    for range_id, (offset, size) in cell.ranges.items():
        edges[(range_id, "start")] = offset
        edges[(range_id, "end")] = offset + size
    return edges


def _delta_map(spread: Cell, sequence: Cell, count: int) -> dict[int, int]:
    """File positions where spread differs from the all-first-variable sequence by 1..count-1."""
    deltas: dict[int, int] = {}
    for position in range(len(spread.file)):
        if position in spread.volatile or position in sequence.volatile:
            continue
        difference = spread.file[position] - sequence.file[position]
        if 1 <= difference <= count - 1:
            deltas[position] = difference
    return deltas


def analyze_target_records(report: dict, base_directory: Path) -> dict[str, object]:
    """Locate the per-statement variable ids in a derivation report; discover stride, offsets, anchor."""
    if report.get("format") != STRIDE_RESULT_FORMAT or report["manifest"].get("phase") != "derivation":
        raise ValueError("a derivation stride report is required")
    cells, errors = load_cells(report, base_directory)
    entries = _entries(report)
    result: dict[str, object] = {
        "format": TARGET_ANALYSIS_FORMAT,
        "result_class": "metadata",
        "claim": "Byte-level location of per-statement variable ids in controlled samples; no semantics claimed.",
        "phase": "derivation",
        "openedge": report["openedge"],
        "compile_source": report["manifest"]["compile_source"],
        "loaded_cases": len(cells),
        "expected_cases": len(entries),
        "errors": errors,
    }
    if errors or len(cells) != len(entries) or not report["execution"]["complete"]:
        result["status"] = "inconclusive"
        return result

    # Discovery uses only spread cases (statement j -> variable j) against sequence cases (all variable 1):
    # the byte that differs by j - 1 at a position is a candidate id of statement j.
    discovery = []
    for case_id, entry in sorted(entries.items()):
        if entry["group"] != COUNT_SPREAD or int(entry["count"]) < 4:
            continue
        sequence = cells.get(f"{COUNT_SEQUENCE}-n{entry['count']}")
        spread = cells[case_id]
        if sequence is None or len(sequence.file) != len(spread.file):
            continue
        discovery.append((int(entry["count"]), spread, _delta_map(spread, sequence, int(entry["count"]))))
    if len(discovery) < 3:
        result.update({"status": "inconclusive", "reason": "need at least three spread cases with four or more statements"})
        return result

    valid_strides: set[int] | None = None
    newest: dict[int, int] = {}
    for count, _spread, deltas in discovery:
        strides: set[int] = set()
        anchors: dict[int, int] = {}
        for position, difference in deltas.items():
            if difference != count - 1:
                continue
            for stride in STRIDE_SEARCH:
                if all(deltas.get(position - stride * (count - index)) == index - 1 for index in range(2, count + 1)):
                    strides.add(stride)
                    anchors.setdefault(stride, position)
                    anchors[stride] = min(anchors[stride], position)
        valid_strides = strides if valid_strides is None else valid_strides & strides
        newest[count] = anchors
    if not valid_strides or len(valid_strides) != 1:
        result.update({"status": "inconclusive", "reason": f"strides consistent with every spread case: {sorted(valid_strides or [])}"})
        return result
    stride = next(iter(valid_strides))

    offsets: set[int] | None = None
    positions: dict[int, int] = {}
    for count, _spread, deltas in discovery:
        position = newest[count][stride]
        positions[count] = position
        partners = {
            offset
            for offset in OFFSET_SEARCH
            if all(deltas.get(position + offset - stride * (count - index)) == index - 1 for index in range(2, count + 1))
        }
        offsets = partners if offsets is None else offsets & partners
    record_offsets = [0, *sorted(offsets or set())]

    candidates: dict[tuple[str, str], int] | None = None
    for count, spread, _deltas in discovery:
        relative = {key: positions[count] - edge for key, edge in _edges(spread).items()}
        candidates = relative if candidates is None else {k: v for k, v in candidates.items() if relative.get(k) == v}
    if not candidates:
        result.update({"status": "inconclusive", "reason": "no range edge anchors the record stack in every case", "stride": stride})
        return result
    ordered = sorted(candidates.items(), key=lambda item: (abs(item[1]), item[0]))
    anchor = {"range_id": ordered[0][0][0], "edge": ordered[0][0][1], "relative_offset": ordered[0][1]}
    alternatives = [{"range_id": k[0], "edge": k[1], "relative_offset": v} for k, v in ordered[1:]]

    # Verification and id encoding over EVERY derivation case that is a plain literal assignment list.
    constants: dict[int, int] = {}
    checked = skipped = 0
    mismatches: list[dict[str, object]] = []
    covered_groups: dict[str, int] = {}
    for case_id, entry in sorted(entries.items()):
        numbers = statement_variable_numbers(entry["statements"])
        if not numbers:
            continue
        cell = cells[case_id]
        edge = _edges(cell).get((anchor["range_id"], anchor["edge"]))
        if edge is None:
            mismatches.append({"case": case_id, "reason": "anchor range missing"})
            continue
        base = edge + anchor["relative_offset"]
        covered_groups[entry["group"]] = covered_groups.get(entry["group"], 0) + 1
        for index, number in enumerate(numbers, start=1):
            for offset in record_offsets:
                position = base - stride * (len(numbers) - index) + offset
                if position < 0 or position >= len(cell.file):
                    mismatches.append({"case": case_id, "statement": index, "offset": offset, "reason": "outside file"})
                elif position in cell.volatile:
                    skipped += 1
                else:
                    checked += 1
                    constants[cell.file[position] - number] = constants.get(cell.file[position] - number, 0) + 1
    constant = max(constants, key=constants.get) if constants else None
    wrong = sum(count for value, count in constants.items() if value != constant)
    result.update(
        {
            "status": "complete" if constant is not None and not mismatches and wrong == 0 else "inconclusive",
            "stride": stride,
            "record_offsets": record_offsets,
            "anchor": anchor,
            "anchor_alternatives": alternatives,
            "id_encoding": {"kind": "declaration-number-plus-constant", "constant": constant, "width_bytes": 1},
            "discovery_cases": [count for count, _s, _d in discovery],
            "verification": {
                "checked_bytes": checked,
                "skipped_volatile": skipped,
                "inconsistent_bytes": wrong,
                "constants_seen": {str(k): v for k, v in sorted(constants.items())},
                "cases_by_group": covered_groups,
                "mismatches": mismatches[:10],
            },
        }
    )
    return result


def freeze_target_rule(analysis: dict, *, analysis_sha256: str, report_sha256: str) -> dict[str, object]:
    if analysis.get("format") != TARGET_ANALYSIS_FORMAT or analysis.get("status") != "complete":
        raise ValueError("a complete target-record analysis is required to freeze a rule")
    return {
        "format": TARGET_RULE_FORMAT,
        "result_class": "metadata",
        "claim": (
            "Frozen byte-layout rule: for N consecutive `ASSIGN sampleValNN = integer literal` statements "
            "in one compile profile, the variable id of each statement is stored at a fixed stride in file "
            "coordinates. Not a decoder; the meaning of the id is not claimed beyond the observed mapping."
        ),
        "profile": {
            "compile_mode": analysis["openedge"]["compile_mode"],
            "compiler_sha256": analysis["openedge"]["executable_sha256"],
            "flags": analysis["openedge"]["flags"],
            "compile_source": analysis["compile_source"],
        },
        "derivation": {"analysis_sha256": analysis_sha256, "report_sha256": report_sha256, "cases": analysis["loaded_cases"]},
        "stride": analysis["stride"],
        "record_offsets": analysis["record_offsets"],
        "anchor": analysis["anchor"],
        "anchor_alternatives": analysis["anchor_alternatives"],
        "id_encoding": analysis["id_encoding"],
        "gate": "every statement of every holdout case: every non-volatile record byte equals declaration number + constant",
    }


def _target_item(rule: dict, entry: dict, cell: Cell) -> list[dict[str, object]]:
    numbers = statement_variable_numbers(entry["statements"])
    case_id = str(entry["case_id"])
    if not numbers:
        return [_item(f"target:{case_id}", "fail", reason="statements are not plain literal assignments")]
    stride = int(rule["stride"])
    constant = int(rule["id_encoding"]["constant"])
    anchor = rule["anchor"]
    edges = _edges(cell)
    key = (anchor["range_id"], anchor["edge"])
    if key not in edges:
        return [_item(f"target:{case_id}", "fail", reason="anchor range missing in holdout R-code")]
    base = edges[key] + int(anchor["relative_offset"])
    items: list[dict[str, object]] = []
    disagreeing = [
        alternative
        for alternative in rule["anchor_alternatives"]
        if (alternative["range_id"], alternative["edge"]) in edges
        and edges[(alternative["range_id"], alternative["edge"])] + int(alternative["relative_offset"]) != base
    ]
    items.append(_item(f"anchor-agreement:{case_id}", "fail" if disagreeing else "pass", disagreeing=disagreeing[:3]))
    wrong: list[dict[str, object]] = []
    unverified: list[int] = []
    checked = 0
    for index, number in enumerate(numbers, start=1):
        verified = 0
        for offset in rule["record_offsets"]:
            position = base - stride * (len(numbers) - index) + int(offset)
            if position < 0 or position >= len(cell.file):
                wrong.append({"statement": index, "offset": offset, "reason": "outside file"})
            elif position in cell.volatile:
                continue
            else:
                verified += 1
                checked += 1
                if cell.file[position] != number + constant:
                    wrong.append(
                        {"statement": index, "offset": offset, "position": position, "observed": cell.file[position], "expected": number + constant}
                    )
        if not verified:
            unverified.append(index)
    status = "fail" if wrong or unverified else "pass"
    items.append(
        _item(
            f"target:{case_id}",
            status,
            statements=len(numbers),
            distinct_variables=len(set(numbers)),
            bytes_checked=checked,
            unverified_statements=unverified,
            mismatches=wrong[:5],
        )
    )
    return items


def validate_target_holdout(
    rule_path: Path,
    derivation_report_path: Path,
    derivation_directory: Path,
    holdout_report_path: Path,
    holdout_directory: Path,
    *,
    rule_sha256: str | None = None,
) -> dict[str, object]:
    """Test a frozen target-record rule on a disjoint holdout. Integrity problems are inconclusive."""
    import json

    result: dict[str, object] = {
        "format": TARGET_VALIDATION_FORMAT,
        "result_class": "metadata",
        "claim": "Holdout validation of a target-record layout rule; no decoder or semantics claimed.",
        "rule_sha256": file_sha256(rule_path),
        "items": [],
        "errors": [],
    }
    errors: list[str] = result["errors"]  # type: ignore[assignment]

    def inconclusive(message: str) -> dict[str, object]:
        errors.append(message)
        result["status"] = "inconclusive"
        return result

    if rule_sha256 is not None and result["rule_sha256"] != rule_sha256.lower():
        return inconclusive("rule file SHA-256 differs from the frozen value")
    rule = json.loads(rule_path.read_text(encoding="utf-8"))
    derivation_report = json.loads(derivation_report_path.read_text(encoding="utf-8"))
    holdout_report = json.loads(holdout_report_path.read_text(encoding="utf-8"))
    if rule.get("format") != TARGET_RULE_FORMAT:
        return inconclusive("not a target-record rule")
    if file_sha256(derivation_report_path) != rule["derivation"]["report_sha256"]:
        return inconclusive("derivation report differs from the one the rule was frozen from")
    if holdout_report.get("format") != STRIDE_RESULT_FORMAT or holdout_report.get("manifest", {}).get("phase") != "holdout-target":
        return inconclusive("a holdout-target stride report is required")
    profile = rule["profile"]
    holdout_openedge = holdout_report["openedge"]
    if (
        holdout_openedge["compile_mode"] != profile["compile_mode"]
        or holdout_openedge["executable_sha256"] != profile["compiler_sha256"]
        or holdout_openedge["flags"] != profile["flags"]
        or holdout_report["manifest"]["compile_source"] != profile["compile_source"]
    ):
        return inconclusive("holdout compile profile or source path differs from the frozen profile")
    derivation_sources = {e["source_sha256"] for e in derivation_report["manifest"]["cases"]}
    if any(e["source_sha256"] in derivation_sources for e in holdout_report["manifest"]["cases"]):
        return inconclusive("holdout reuses a derivation source")

    holdout_cells, holdout_errors = load_cells(holdout_report, holdout_directory)
    errors.extend(holdout_errors)
    entries = _entries(holdout_report)
    if errors or len(holdout_cells) != len(entries) or not holdout_report["execution"]["complete"]:
        return inconclusive("holdout artifacts are incomplete or unverifiable")

    items: list[dict[str, object]] = []
    for case_id, entry in entries.items():
        items.extend(_target_item(rule, entry, holdout_cells[case_id]))
    failed = [item for item in items if item["status"] != "pass"]
    result.update(
        {
            "phase": "holdout-target",
            "status": "fail" if failed else ("pass" if items else "inconclusive"),
            "gated_items": len(items),
            "failed_items": len(failed),
            "items": items,
        }
    )
    return result
