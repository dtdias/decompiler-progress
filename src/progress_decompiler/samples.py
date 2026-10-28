"""Controlled ABL samples for evidence-based R-code format research."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path

from .corpus import extract_procedures
from .encoding import encode_cp850, write_bytes_atomically, write_reconstructed_source


def assert_safe_output_directory(
    output_directory: Path,
    corpus_directory: Path = Path("referencias"),
) -> None:
    """Keep generated artifacts outside the read-only reference corpus."""
    output = output_directory.resolve()
    corpus = corpus_directory.resolve()
    if output == corpus or corpus in output.parents:
        raise ValueError("output directory must not be inside referencias")


def _write_manifest(output_directory: Path, manifest: dict[str, object]) -> None:
    path = output_directory / "manifest.json"
    write_bytes_atomically(
        path,
        (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
    )


def _source_sha256(source: str) -> str:
    return sha256(encode_cp850(source)).hexdigest()


@dataclass(frozen=True)
class ControlledSample:
    identifier: str
    construct: str
    procedure_name: str
    source: str


SAMPLES = (
    ControlledSample(
        identifier="01_procedure_marker",
        construct="procedure marker baseline",
        procedure_name="SampleProcedureMarker",
        source=(
            "/* Controlled sample: procedure marker baseline. */\r\n"
            "PROCEDURE SampleProcedureMarker:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledSample(
        identifier="02_assign",
        construct="ASSIGN",
        procedure_name="SampleAssign",
        source=(
            "/* Controlled sample: ASSIGN only. */\r\n"
            "DEFINE VARIABLE sampleValue AS CHARACTER NO-UNDO.\r\n"
            "PROCEDURE SampleAssign:\r\n"
            "  ASSIGN sampleValue = \"ação\".\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledSample(
        identifier="03_if_else",
        construct="IF THEN ELSE",
        procedure_name="SampleIfElse",
        source=(
            "/* Controlled sample: IF THEN ELSE only. */\r\n"
            "PROCEDURE SampleIfElse:\r\n"
            "  IF TRUE THEN\r\n"
            "    MESSAGE \"yes\".\r\n"
            "  ELSE\r\n"
            "    MESSAGE \"no\".\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledSample(
        identifier="04_do_loop",
        construct="DO loop",
        procedure_name="SampleDoLoop",
        source=(
            "/* Controlled sample: DO loop only. */\r\n"
            "DEFINE VARIABLE sampleIndex AS INTEGER NO-UNDO.\r\n"
            "PROCEDURE SampleDoLoop:\r\n"
            "  DO sampleIndex = 1 TO 2:\r\n"
            "    MESSAGE sampleIndex.\r\n"
            "  END.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
)


@dataclass(frozen=True)
class ControlledExperiment:
    identifier: str
    construct: str
    procedure_name: str
    baseline_source: str
    variant_source: str


EXPERIMENTS = (
    ControlledExperiment(
        identifier="assign",
        construct="ASSIGN",
        procedure_name="ExperimentAssign",
        baseline_source=(
            "/* Controlled baseline: ASSIGN experiment. */\r\n"
            "DEFINE VARIABLE sampleValue AS CHARACTER NO-UNDO.\r\n"
            "PROCEDURE ExperimentAssign:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Controlled variant: ASSIGN experiment. */\r\n"
            "DEFINE VARIABLE sampleValue AS CHARACTER NO-UNDO.\r\n"
            "PROCEDURE ExperimentAssign:\r\n"
            "  ASSIGN sampleValue = \"ação\".\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledExperiment(
        identifier="if_else",
        construct="IF THEN ELSE",
        procedure_name="ExperimentIfElse",
        baseline_source=(
            "/* Controlled baseline: IF THEN ELSE experiment. */\r\n"
            "PROCEDURE ExperimentIfElse:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Controlled variant: IF THEN ELSE experiment. */\r\n"
            "PROCEDURE ExperimentIfElse:\r\n"
            "  IF TRUE THEN\r\n"
            "    MESSAGE \"yes\".\r\n"
            "  ELSE\r\n"
            "    MESSAGE \"no\".\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledExperiment(
        identifier="do_loop",
        construct="DO loop",
        procedure_name="ExperimentDoLoop",
        baseline_source=(
            "/* Controlled baseline: DO loop experiment. */\r\n"
            "DEFINE VARIABLE sampleIndex AS INTEGER NO-UNDO.\r\n"
            "PROCEDURE ExperimentDoLoop:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Controlled variant: DO loop experiment. */\r\n"
            "DEFINE VARIABLE sampleIndex AS INTEGER NO-UNDO.\r\n"
            "PROCEDURE ExperimentDoLoop:\r\n"
            "  DO sampleIndex = 1 TO 2:\r\n"
            "    MESSAGE sampleIndex.\r\n"
            "  END.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
)


@dataclass(frozen=True)
class StabilityCase:
    case_id: str
    changed_axis: str
    target: str
    literal_value: int
    source: str


_STABILITY_PREFIX = (
    "DEFINE VARIABLE sampleA AS INTEGER NO-UNDO.\r\n"
    "DEFINE VARIABLE sampleB AS INTEGER NO-UNDO.\r\n"
    "PROCEDURE StabilityProbe:\r\n"
    ""
)


STABILITY_CASES = (
    StabilityCase("assign_a_101", "literal", "sampleA", 101, _STABILITY_PREFIX + "  ASSIGN sampleA = 101.\r\nEND PROCEDURE.\r\n"),
    StabilityCase("assign_a_102", "literal", "sampleA", 102, _STABILITY_PREFIX + "  ASSIGN sampleA = 102.\r\nEND PROCEDURE.\r\n"),
    StabilityCase("assign_a_257", "literal", "sampleA", 257, _STABILITY_PREFIX + "  ASSIGN sampleA = 257.\r\nEND PROCEDURE.\r\n"),
    StabilityCase("assign_b_101", "target", "sampleB", 101, _STABILITY_PREFIX + "  ASSIGN sampleB = 101.\r\nEND PROCEDURE.\r\n"),
    StabilityCase(
        "assign_b_513",
        "holdout",
        "sampleB",
        513,
        _STABILITY_PREFIX + "  ASSIGN sampleB = 513.\r\nEND PROCEDURE.\r\n",
    ),
)


STABILITY_COMPARISONS = (
    {"comparison_id": "literal_low_step", "left_case": "assign_a_101", "right_case": "assign_a_102", "axis": "literal", "role": "derivation"},
    {"comparison_id": "literal_boundary", "left_case": "assign_a_101", "right_case": "assign_a_257", "axis": "literal", "role": "derivation"},
    {"comparison_id": "literal_consistency", "left_case": "assign_a_102", "right_case": "assign_a_257", "axis": "literal", "role": "derivation"},
    {"comparison_id": "target_a_b", "left_case": "assign_a_101", "right_case": "assign_b_101", "axis": "target", "role": "derivation"},
    {"comparison_id": "mixed_102_b101", "left_case": "assign_a_102", "right_case": "assign_b_101", "axis": "mixed", "role": "diagnostic"},
    {"comparison_id": "mixed_257_b101", "left_case": "assign_a_257", "right_case": "assign_b_101", "axis": "mixed", "role": "diagnostic"},
)


@dataclass(frozen=True)
class AssignOperandCase:
    case_id: str
    role: str
    axis: str
    target: str
    literal_value: int
    source: str


@dataclass(frozen=True)
class AssignInstructionCase:
    case_id: str
    role: str
    axis: str
    alpha_name: str
    beta_name: str
    declaration_order: tuple[str, ...]
    alpha_operations: tuple[tuple[str, int], ...]
    beta_operations: tuple[tuple[str, int], ...]
    source: str


_ASSIGN_OPERAND_PREFIX = (
    "DEFINE VARIABLE sampleA AS INTEGER NO-UNDO.\r\n"
    "DEFINE VARIABLE sampleB AS INTEGER NO-UNDO.\r\n"
    "DEFINE VARIABLE sampleC AS INTEGER NO-UNDO.\r\n"
    "DEFINE VARIABLE sampleD AS INTEGER NO-UNDO.\r\n"
    "DEFINE VARIABLE seedA AS INTEGER NO-UNDO.\r\n"
    "DEFINE VARIABLE seedB AS INTEGER NO-UNDO.\r\n"
    "DEFINE VARIABLE seedC AS INTEGER NO-UNDO.\r\n"
    "DEFINE VARIABLE seedD AS INTEGER NO-UNDO.\r\n"
    "PROCEDURE LiteralSeed:\r\n"
    "  ASSIGN seedA = 101.\r\n"
    "  ASSIGN seedB = 257.\r\n"
    "  ASSIGN seedC = 513.\r\n"
    "  ASSIGN seedD = 769.\r\n"
    "END PROCEDURE.\r\n"
    "PROCEDURE OperandProbe:\r\n"
)


def _assign_operand_source(target: str, literal_value: int) -> str:
    return _ASSIGN_OPERAND_PREFIX + f"  ASSIGN {target} = {literal_value}.\r\nEND PROCEDURE.\r\n"


def _assign_operand_case(
    case_id: str,
    role: str,
    axis: str,
    target: str,
    literal_value: int,
) -> AssignOperandCase:
    return AssignOperandCase(
        case_id=case_id,
        role=role,
        axis=axis,
        target=target,
        literal_value=literal_value,
        source=_assign_operand_source(target, literal_value),
    )


ASSIGN_OPERAND_DERIVATION_CASES = (
    _assign_operand_case("assign_operand_d1_a101", "derivation", "baseline", "sampleA", 101),
    _assign_operand_case("assign_operand_d2_a257", "derivation", "literal", "sampleA", 257),
    _assign_operand_case("assign_operand_d3_a513", "derivation", "literal", "sampleA", 513),
    _assign_operand_case("assign_operand_d4_a769", "derivation", "literal", "sampleA", 769),
    _assign_operand_case("assign_operand_d5_b101", "derivation", "target", "sampleB", 101),
    _assign_operand_case("assign_operand_d6_c101", "derivation", "target", "sampleC", 101),
    _assign_operand_case("assign_operand_d7_d101", "derivation", "target", "sampleD", 101),
    _assign_operand_case("assign_operand_d8_b257", "derivation", "mixed", "sampleB", 257),
)


ASSIGN_OPERAND_HOLDOUT_CASES = (
    _assign_operand_case("assign_operand_h1_c513", "holdout", "holdout", "sampleC", 513),
    _assign_operand_case("assign_operand_h2_d769", "holdout", "holdout", "sampleD", 769),
)


ASSIGN_OPERAND_COMPARISONS = (
    {"comparison_id": "literal_a101_a257", "left_case": "assign_operand_d1_a101", "right_case": "assign_operand_d2_a257", "axis": "literal", "role": "derivation"},
    {"comparison_id": "literal_a101_a513", "left_case": "assign_operand_d1_a101", "right_case": "assign_operand_d3_a513", "axis": "literal", "role": "derivation"},
    {"comparison_id": "literal_a101_a769", "left_case": "assign_operand_d1_a101", "right_case": "assign_operand_d4_a769", "axis": "literal", "role": "derivation"},
    {"comparison_id": "literal_b101_b257", "left_case": "assign_operand_d5_b101", "right_case": "assign_operand_d8_b257", "axis": "literal", "role": "derivation"},
    {"comparison_id": "target_a101_b101", "left_case": "assign_operand_d1_a101", "right_case": "assign_operand_d5_b101", "axis": "target", "role": "derivation"},
    {"comparison_id": "target_a101_c101", "left_case": "assign_operand_d1_a101", "right_case": "assign_operand_d6_c101", "axis": "target", "role": "derivation"},
    {"comparison_id": "target_a101_d101", "left_case": "assign_operand_d1_a101", "right_case": "assign_operand_d7_d101", "axis": "target", "role": "derivation"},
    {"comparison_id": "target_a257_b257", "left_case": "assign_operand_d2_a257", "right_case": "assign_operand_d8_b257", "axis": "target", "role": "derivation"},
    {"comparison_id": "mixed_a101_b257", "left_case": "assign_operand_d1_a101", "right_case": "assign_operand_d8_b257", "axis": "mixed", "role": "diagnostic"},
)


_INSTRUCTION_VARIABLES = ("sampleA", "sampleB", "sampleC", "sampleD")


def _instruction_source(
    *,
    alpha_name: str,
    beta_name: str,
    declaration_order: tuple[str, ...],
    alpha_operations: tuple[tuple[str, int], ...],
    beta_operations: tuple[tuple[str, int], ...],
    source_prefix: str = "",
    source_suffix: str = "",
) -> str:
    declarations = "".join(
        f"DEFINE VARIABLE {name} AS INTEGER NO-UNDO.\r\n"
        for name in declaration_order
    )

    def procedure(name: str, operations: tuple[tuple[str, int], ...]) -> str:
        body = "".join(f"  ASSIGN {target} = {value}.\r\n" for target, value in operations)
        body += "  RETURN.\r\n"
        return f"PROCEDURE {name}:\r\n{body}END PROCEDURE.\r\n"

    return (
        source_prefix
        + declarations
        + procedure(alpha_name, alpha_operations)
        + procedure(beta_name, beta_operations)
        + source_suffix
    )


def _assign_instruction_case(
    case_id: str,
    role: str,
    axis: str,
    *,
    alpha_name: str = "FrameAlpha",
    beta_name: str = "FrameBeta",
    declaration_order: tuple[str, ...] = _INSTRUCTION_VARIABLES,
    alpha_operations: tuple[tuple[str, int], ...] = (),
    beta_operations: tuple[tuple[str, int], ...] = (),
    source_prefix: str = "",
    source_suffix: str = "",
) -> AssignInstructionCase:
    return AssignInstructionCase(
        case_id=case_id,
        role=role,
        axis=axis,
        alpha_name=alpha_name,
        beta_name=beta_name,
        declaration_order=declaration_order,
        alpha_operations=alpha_operations,
        beta_operations=beta_operations,
        source=_instruction_source(
            alpha_name=alpha_name,
            beta_name=beta_name,
            declaration_order=declaration_order,
            alpha_operations=alpha_operations,
            beta_operations=beta_operations,
            source_prefix=source_prefix,
            source_suffix=source_suffix,
        ),
    )


ASSIGN_INSTRUCTION_DERIVATION_CASES = (
    _assign_instruction_case("assign_instruction_none", "derivation", "presence"),
    _assign_instruction_case(
        "assign_instruction_one_alpha",
        "derivation",
        "presence",
        alpha_operations=(("sampleA", 101),),
    ),
    _assign_instruction_case(
        "assign_instruction_one_beta",
        "derivation",
        "procedure",
        beta_operations=(("sampleA", 101),),
    ),
    _assign_instruction_case(
        "assign_instruction_two_ab",
        "derivation",
        "order",
        alpha_operations=(("sampleA", 101), ("sampleB", 257)),
    ),
    _assign_instruction_case(
        "assign_instruction_two_ba",
        "derivation",
        "order",
        alpha_operations=(("sampleB", 257), ("sampleA", 101)),
    ),
    _assign_instruction_case(
        "assign_instruction_two_swap",
        "derivation",
        "operand",
        alpha_operations=(("sampleA", 257), ("sampleB", 101)),
    ),
    _assign_instruction_case(
        "assign_instruction_two_target_swap",
        "derivation",
        "target",
        alpha_operations=(("sampleB", 101), ("sampleA", 257)),
    ),
    _assign_instruction_case(
        "assign_instruction_three_aba",
        "derivation",
        "count",
        alpha_operations=(("sampleA", 101), ("sampleB", 257), ("sampleA", 101)),
    ),
    _assign_instruction_case(
        "assign_instruction_two_decl_reordered",
        "derivation",
        "declaration",
        declaration_order=("sampleD", "sampleC", "sampleB", "sampleA"),
        alpha_operations=(("sampleA", 101), ("sampleB", 257)),
    ),
    _assign_instruction_case(
        "assign_instruction_one_renamed",
        "derivation",
        "procedure_name",
        alpha_name="FrameGamma",
        alpha_operations=(("sampleA", 101),),
    ),
    _assign_instruction_case(
        "assign_instruction_one_comment_changed",
        "derivation",
        "comment",
        alpha_operations=(("sampleA", 101),),
        source_prefix="/* SOURCE-CONTROL-COMMENT-ALPHA */\r\n",
    ),
    _assign_instruction_case(
        "assign_instruction_one_whitespace_changed",
        "derivation",
        "whitespace",
        alpha_operations=(("sampleA", 101),),
        source_prefix="\r\n\r\n",
    ),
    _assign_instruction_case(
        "assign_instruction_one_trailing_comment",
        "derivation",
        "trailing_comment",
        alpha_operations=(("sampleA", 101),),
        source_suffix="/* TRAILING-SOURCE-CONTROL-ALPHA */\r\n",
    ),
    _assign_instruction_case(
        "assign_instruction_one_trailing_whitespace",
        "derivation",
        "trailing_whitespace",
        alpha_operations=(("sampleA", 101),),
        source_suffix="\r\n\r\n",
    ),
)


ASSIGN_INSTRUCTION_COMPARISONS = (
    {
        "comparison_id": "presence_none_one",
        "left_case": "assign_instruction_none",
        "right_case": "assign_instruction_one_alpha",
        "axis": "presence",
        "role": "derivation",
    },
    {
        "comparison_id": "procedure_alpha_beta",
        "left_case": "assign_instruction_one_alpha",
        "right_case": "assign_instruction_one_beta",
        "axis": "procedure",
        "role": "derivation",
    },
    {
        "comparison_id": "order_ab_ba",
        "left_case": "assign_instruction_two_ab",
        "right_case": "assign_instruction_two_ba",
        "axis": "order",
        "role": "derivation",
    },
    {
        "comparison_id": "operand_ab_swap",
        "left_case": "assign_instruction_two_ab",
        "right_case": "assign_instruction_two_swap",
        "axis": "operand",
        "role": "derivation",
    },
    {
        "comparison_id": "target_ab_target_swap",
        "left_case": "assign_instruction_two_ab",
        "right_case": "assign_instruction_two_target_swap",
        "axis": "target",
        "role": "derivation",
    },
    {
        "comparison_id": "count_two_three",
        "left_case": "assign_instruction_two_ab",
        "right_case": "assign_instruction_three_aba",
        "axis": "count",
        "role": "diagnostic",
    },
    {
        "comparison_id": "declaration_ab_reordered",
        "left_case": "assign_instruction_two_ab",
        "right_case": "assign_instruction_two_decl_reordered",
        "axis": "declaration",
        "role": "diagnostic",
    },
    {
        "comparison_id": "procedure_name_alpha_gamma",
        "left_case": "assign_instruction_one_alpha",
        "right_case": "assign_instruction_one_renamed",
        "axis": "procedure_name",
        "role": "diagnostic",
    },
    {
        "comparison_id": "comment_one_alpha",
        "left_case": "assign_instruction_one_alpha",
        "right_case": "assign_instruction_one_comment_changed",
        "axis": "comment",
        "role": "diagnostic",
    },
    {
        "comparison_id": "whitespace_one_alpha",
        "left_case": "assign_instruction_one_alpha",
        "right_case": "assign_instruction_one_whitespace_changed",
        "axis": "whitespace",
        "role": "diagnostic",
    },
    {
        "comparison_id": "trailing_comment_one_alpha",
        "left_case": "assign_instruction_one_alpha",
        "right_case": "assign_instruction_one_trailing_comment",
        "axis": "trailing_comment",
        "role": "diagnostic",
    },
    {
        "comparison_id": "trailing_whitespace_one_alpha",
        "left_case": "assign_instruction_one_alpha",
        "right_case": "assign_instruction_one_trailing_whitespace",
        "axis": "trailing_whitespace",
        "role": "diagnostic",
    },
)


ASSIGN_INSTRUCTION_HOLDOUT_CASES = (
    _assign_instruction_case(
        "assign_instruction_h1_one_beta",
        "holdout",
        "holdout",
        beta_operations=(("sampleB", 257),),
    ),
    _assign_instruction_case(
        "assign_instruction_h2_three_bab",
        "holdout",
        "holdout",
        alpha_operations=(("sampleB", 257), ("sampleA", 101), ("sampleB", 257)),
    ),
)


def write_controlled_samples(
    output_directory: Path,
    *,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Create CP850 research inputs; compilation remains an explicit external action."""
    assert_safe_output_directory(output_directory, corpus_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    manifest_samples: list[dict[str, str]] = []
    for sample in SAMPLES:
        source_path = output_directory / f"{sample.identifier}.p"
        write_reconstructed_source(source_path, sample.source)
        manifest_samples.append(
            {
                "identifier": sample.identifier,
                "construct": sample.construct,
                "procedure_name": sample.procedure_name,
                "source_file": source_path.name,
                "source_sha256": _source_sha256(sample.source),
            }
        )
    manifest = {
        "format": "controlled-abl-samples-v1",
        "source_encoding": "cp850",
        "claim": "Inputs for controlled compilation; not recovered output.",
        "samples": manifest_samples,
    }
    _write_manifest(output_directory, manifest)
    return manifest


def write_controlled_experiments(
    output_directory: Path,
    *,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Write paired baseline/variant sources; compilation remains opt-in."""
    assert_safe_output_directory(output_directory, corpus_directory)
    baseline_directory = output_directory / "baseline"
    variant_directory = output_directory / "variant"
    baseline_directory.mkdir(parents=True, exist_ok=True)
    variant_directory.mkdir(parents=True, exist_ok=True)
    experiments: list[dict[str, str]] = []
    for experiment in EXPERIMENTS:
        baseline = baseline_directory / f"{experiment.identifier}.p"
        variant = variant_directory / f"{experiment.identifier}.p"
        write_reconstructed_source(baseline, experiment.baseline_source)
        write_reconstructed_source(variant, experiment.variant_source)
        experiments.append(
            {
                "identifier": experiment.identifier,
                "construct": experiment.construct,
                "procedure_name": experiment.procedure_name,
                "baseline_source": f"baseline/{baseline.name}",
                "variant_source": f"variant/{variant.name}",
                "baseline_sha256": _source_sha256(experiment.baseline_source),
                "variant_sha256": _source_sha256(experiment.variant_source),
            }
        )
    manifest = {
        "format": "controlled-abl-experiments-v1",
        "source_encoding": "cp850",
        "claim": "Paired inputs for controlled compilation; not recovered output.",
        "experiments": experiments,
    }
    _write_manifest(output_directory, manifest)
    return manifest


def write_stability_experiments(
    output_directory: Path,
    *,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Write single-axis ASSIGN cases for repeat-volatility analysis."""
    assert_safe_output_directory(output_directory, corpus_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    manifest_cases: list[dict[str, str]] = []
    for case in STABILITY_CASES:
        source_path = output_directory / f"{case.case_id}.p"
        write_reconstructed_source(source_path, case.source)
        manifest_cases.append(
            {
                "case_id": case.case_id,
                "changed_axis": case.changed_axis,
                "role": "holdout" if case.changed_axis == "holdout" else "derivation",
                "target": case.target,
                "literal_value": case.literal_value,
                "source_file": source_path.name,
                "source_sha256": _source_sha256(case.source),
            }
        )
    manifest = {
        "format": "controlled-abl-stability-v2",
        "source_encoding": "cp850",
        "claim": "Single-axis inputs for volatility analysis; no opcode interpretation.",
        "cases": manifest_cases,
        "comparisons": [dict(item) for item in STABILITY_COMPARISONS],
    }
    _write_manifest(output_directory, manifest)
    return manifest


def write_stability_holdout(
    output_directory: Path,
    *,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, str]:
    """Write only sealed holdout input; derivation cases are not emitted."""
    assert_safe_output_directory(output_directory, corpus_directory)
    case = next(item for item in STABILITY_CASES if item.changed_axis == "holdout")
    output_directory.mkdir(parents=True, exist_ok=True)
    source_path = output_directory / f"{case.case_id}.p"
    write_reconstructed_source(source_path, case.source)
    return {
        "format": "controlled-abl-stability-holdout-v1",
        "case_id": case.case_id,
        "target": case.target,
        "literal_value": case.literal_value,
        "source_file": source_path.name,
        "source_sha256": _source_sha256(case.source),
        "source_encoding": "cp850",
    }


def _assign_operand_manifest_case(case: AssignOperandCase, source_path: Path) -> dict[str, object]:
    return {
        "case_id": case.case_id,
        "role": case.role,
        "axis": case.axis,
        "target": case.target,
        "literal_value": case.literal_value,
        "source_file": source_path.name,
        "source_sha256": _source_sha256(case.source),
    }


def write_assign_operand_experiments(
    output_directory: Path,
    *,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Write derivation-only ASSIGN operand-reference cases."""
    assert_safe_output_directory(output_directory, corpus_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    cases = []
    for case in ASSIGN_OPERAND_DERIVATION_CASES:
        source_path = output_directory / f"{case.case_id}.p"
        write_reconstructed_source(source_path, case.source)
        cases.append(_assign_operand_manifest_case(case, source_path))
    manifest = {
        "format": "controlled-abl-assign-operand-v1",
        "source_encoding": "cp850",
        "claim": "Fixed-seed ASSIGN operand-reference inputs; sources are not recovered output.",
        "oracle_policy": {
            "sidecars": ["RCODE-INFO", "LISTING", "XREF", "DEBUG-LIST"],
            "use": "audit-only",
            "parser_input": "r-code-only",
        },
        "cases": cases,
        "comparisons": [dict(item) for item in ASSIGN_OPERAND_COMPARISONS],
    }
    _write_manifest(output_directory, manifest)
    return manifest


def write_assign_operand_holdouts(
    output_directory: Path,
    *,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Write sealed ASSIGN operand holdouts only; no derivation cases."""
    assert_safe_output_directory(output_directory, corpus_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    cases = []
    for case in ASSIGN_OPERAND_HOLDOUT_CASES:
        source_path = output_directory / f"{case.case_id}.p"
        write_reconstructed_source(source_path, case.source)
        cases.append(_assign_operand_manifest_case(case, source_path))
    manifest = {
        "format": "controlled-abl-assign-operand-holdout-v1",
        "source_encoding": "cp850",
        "claim": "Blind ASSIGN operand-reference inputs; source is not recovered output.",
        "oracle_policy": {
            "sidecars": ["RCODE-INFO", "LISTING", "XREF", "DEBUG-LIST"],
            "use": "audit-only",
            "parser_input": "r-code-only",
        },
        "cases": cases,
    }
    _write_manifest(output_directory, manifest)
    return manifest


def _assign_instruction_manifest_case(
    case: AssignInstructionCase,
    source_path: Path,
) -> dict[str, object]:
    return {
        "case_id": case.case_id,
        "role": case.role,
        "axis": case.axis,
        "alpha_name": case.alpha_name,
        "beta_name": case.beta_name,
        "declaration_order": list(case.declaration_order),
        "alpha_operations": [
            {"target": target, "literal_value": value}
            for target, value in case.alpha_operations
        ],
        "beta_operations": [
            {"target": target, "literal_value": value}
            for target, value in case.beta_operations
        ],
        "source_file": source_path.name,
        "source_sha256": _source_sha256(case.source),
    }


def write_assign_instruction_experiments(
    output_directory: Path,
    *,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Write fixed-inventory ASSIGN instruction-frame derivation cases."""
    assert_safe_output_directory(output_directory, corpus_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    cases = []
    for case in ASSIGN_INSTRUCTION_DERIVATION_CASES:
        source_path = output_directory / f"{case.case_id}.p"
        write_reconstructed_source(source_path, case.source)
        cases.append(_assign_instruction_manifest_case(case, source_path))
    manifest = {
        "format": "controlled-abl-assign-instruction-frame-v4",
        "source_encoding": "cp850",
        "claim": "Fixed-inventory ASSIGN frame inputs; sources are not recovered output.",
        "oracle_policy": {
            "sidecars": ["RCODE-INFO", "LISTING", "XREF", "DEBUG-LIST"],
            "use": "audit-only",
            "parser_input": "r-code-only",
        },
        "cases": cases,
        "comparisons": [dict(item) for item in ASSIGN_INSTRUCTION_COMPARISONS],
        "compile_modes": ["normal", "min-size"],
    }
    _write_manifest(output_directory, manifest)
    return manifest


def write_assign_instruction_holdouts(
    output_directory: Path,
    *,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Write sealed ASSIGN frame holdouts only; no derivation cases."""
    assert_safe_output_directory(output_directory, corpus_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    cases = []
    for case in ASSIGN_INSTRUCTION_HOLDOUT_CASES:
        source_path = output_directory / f"{case.case_id}.p"
        write_reconstructed_source(source_path, case.source)
        cases.append(_assign_instruction_manifest_case(case, source_path))
    manifest = {
        "format": "controlled-abl-assign-instruction-frame-holdout-v4",
        "source_encoding": "cp850",
        "claim": "Blind ASSIGN frame inputs; sources are not recovered output.",
        "oracle_policy": {
            "sidecars": ["RCODE-INFO", "LISTING", "XREF", "DEBUG-LIST"],
            "use": "audit-only",
            "parser_input": "r-code-only",
        },
        "cases": cases,
        "compile_modes": ["normal", "min-size"],
    }
    _write_manifest(output_directory, manifest)
    return manifest


def compare_compiled_samples(source_directory: Path, r_code_directory: Path) -> list[dict[str, object]]:
    """Verify only declared procedure markers in explicitly supplied compiled samples."""
    manifest_path = source_directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    results: list[dict[str, object]] = []
    for sample in manifest["samples"]:
        r_code_path = r_code_directory / Path(sample["source_file"]).with_suffix(".r").name
        result: dict[str, object] = {
            "identifier": sample["identifier"],
            "construct": sample["construct"],
            "r_code": str(r_code_path),
        }
        if not r_code_path.is_file():
            result["status"] = "missing_r_code"
        else:
            procedures = extract_procedures(r_code_path)
            matching = next(
                (procedure for procedure in procedures if procedure.name.casefold() == sample["procedure_name"].casefold()),
                None,
            )
            if matching is None:
                result["status"] = "marker_not_found"
            else:
                result["status"] = "structural_marker_verified"
                result["evidence"] = asdict(matching)
        results.append(result)
    return results
