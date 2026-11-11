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
    source_stem: str | None = None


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
    ControlledExperiment(
        identifier="repeat_loop",
        construct="REPEAT loop",
        procedure_name="ExperimentRepeatLoop",
        baseline_source=(
            "/* Controlled baseline: REPEAT loop experiment. */\r\n"
            "PROCEDURE ExperimentRepeatLoop:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Controlled variant: REPEAT loop experiment. */\r\n"
            "PROCEDURE ExperimentRepeatLoop:\r\n"
            "  REPEAT:\r\n"
            "    LEAVE.\r\n"
            "  END.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledExperiment(
        identifier="do_while",
        construct="DO WHILE",
        procedure_name="ExperimentDoWhile",
        baseline_source=(
            "/* Controlled baseline: DO WHILE experiment. */\r\n"
            "DEFINE VARIABLE loopIndex AS INTEGER NO-UNDO.\r\n"
            "PROCEDURE ExperimentDoWhile:\r\n"
            "  ASSIGN loopIndex = 0.\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Controlled variant: DO WHILE experiment. */\r\n"
            "DEFINE VARIABLE loopIndex AS INTEGER NO-UNDO.\r\n"
            "PROCEDURE ExperimentDoWhile:\r\n"
            "  ASSIGN loopIndex = 0.\r\n"
            "  DO WHILE loopIndex < 1:\r\n"
            "    ASSIGN loopIndex = loopIndex + 1.\r\n"
            "  END.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledExperiment(
        identifier="case",
        construct="CASE",
        procedure_name="ExperimentCase",
        baseline_source=(
            "/* Controlled baseline: CASE experiment. */\r\n"
            "DEFINE VARIABLE caseValue AS INTEGER NO-UNDO.\r\n"
            "PROCEDURE ExperimentCase:\r\n"
            "  ASSIGN caseValue = 1.\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Controlled variant: CASE experiment. */\r\n"
            "DEFINE VARIABLE caseValue AS INTEGER NO-UNDO.\r\n"
            "PROCEDURE ExperimentCase:\r\n"
            "  ASSIGN caseValue = 1.\r\n"
            "  CASE caseValue:\r\n"
            "    WHEN 1 THEN MESSAGE \"one\".\r\n"
            "    OTHERWISE MESSAGE \"other\".\r\n"
            "  END CASE.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledExperiment(
        identifier="run_procedure",
        construct="RUN procedure",
        procedure_name="ExperimentRun",
        baseline_source=(
            "/* Controlled baseline: RUN procedure experiment. */\r\n"
            "PROCEDURE ExperimentRun:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
            "PROCEDURE ExperimentRunCallee:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Controlled variant: RUN procedure experiment. */\r\n"
            "PROCEDURE ExperimentRun:\r\n"
            "  RUN ExperimentRunCallee.\r\n"
            "END PROCEDURE.\r\n"
            "PROCEDURE ExperimentRunCallee:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledExperiment(
        identifier="internal_function",
        construct="internal FUNCTION",
        procedure_name="ExperimentFunction",
        baseline_source=(
            "/* Controlled baseline: internal FUNCTION experiment. */\r\n"
            "FUNCTION AddOne RETURNS INTEGER (inputValue AS INTEGER):\r\n"
            "  RETURN inputValue + 1.\r\n"
            "END FUNCTION.\r\n"
            "PROCEDURE ExperimentFunction:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Controlled variant: internal FUNCTION experiment. */\r\n"
            "FUNCTION AddOne RETURNS INTEGER (inputValue AS INTEGER):\r\n"
            "  RETURN inputValue + 1.\r\n"
            "END FUNCTION.\r\n"
            "PROCEDURE ExperimentFunction:\r\n"
            "  DEFINE VARIABLE functionValue AS INTEGER NO-UNDO.\r\n"
            "  ASSIGN functionValue = AddOne(1).\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledExperiment(
        identifier="for_each_temp_table",
        construct="FOR EACH temp-table",
        procedure_name="ExperimentForEach",
        baseline_source=(
            "/* Controlled baseline: FOR EACH temp-table experiment. */\r\n"
            "DEFINE TEMP-TABLE ttSample NO-UNDO\r\n"
            "  FIELD sampleValue AS INTEGER.\r\n"
            "PROCEDURE ExperimentForEach:\r\n"
            "  CREATE ttSample.\r\n"
            "  ASSIGN ttSample.sampleValue = 1.\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Controlled variant: FOR EACH temp-table experiment. */\r\n"
            "DEFINE TEMP-TABLE ttSample NO-UNDO\r\n"
            "  FIELD sampleValue AS INTEGER.\r\n"
            "PROCEDURE ExperimentForEach:\r\n"
            "  CREATE ttSample.\r\n"
            "  ASSIGN ttSample.sampleValue = 1.\r\n"
            "  FOR EACH ttSample:\r\n"
            "    MESSAGE ttSample.sampleValue.\r\n"
            "  END.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledExperiment(
        identifier="do_transaction",
        construct="DO TRANSACTION",
        procedure_name="ExperimentTransaction",
        baseline_source=(
            "/* Controlled baseline: DO TRANSACTION experiment. */\r\n"
            "PROCEDURE ExperimentTransaction:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Controlled variant: DO TRANSACTION experiment. */\r\n"
            "PROCEDURE ExperimentTransaction:\r\n"
            "  DO TRANSACTION ON ERROR UNDO, LEAVE:\r\n"
            "    MESSAGE \"transaction\".\r\n"
            "  END.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledExperiment(
        identifier="message",
        construct="MESSAGE",
        procedure_name="ExperimentMessage",
        baseline_source=(
            "/* Controlled baseline: MESSAGE experiment. */\r\n"
            "PROCEDURE ExperimentMessage:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Controlled variant: MESSAGE experiment. */\r\n"
            "PROCEDURE ExperimentMessage:\r\n"
            "  MESSAGE \"message\".\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
)


OPCODE_HOLDOUT_EXPERIMENTS = (
    ControlledExperiment(
        identifier="repeat_loop_holdout",
        construct="REPEAT loop holdout",
        procedure_name="ExperimentRepeatLoop",
        source_stem="repeat_loop",
        baseline_source=(
            "/* Controlled baseline: REPEAT loop experiment. */\r\n"
            "PROCEDURE ExperimentRepeatLoop:\r\n"
            "  RETURN.\r\n"
            "end procedure.\r\n"
        ),
        variant_source=(
            "/* Controlled variant: REPEAT loop experiment. */\r\n"
            "PROCEDURE ExperimentRepeatLoop:\r\n"
            "  REPEAT:\r\n"
            "    LEAVE.\r\n"
            "  END.\r\n"
            "end procedure.\r\n"
        ),
    ),
    ControlledExperiment(
        identifier="comment_control_holdout",
        construct="comment control holdout",
        procedure_name="HoldoutCommentControl",
        baseline_source=(
            "/* Holdout comment control A. */\r\n"
            "PROCEDURE HoldoutCommentControl:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Holdout comment control B. */\r\n"
            "PROCEDURE HoldoutCommentControl:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledExperiment(
        identifier="procedure_name_control_holdout",
        construct="procedure name control holdout",
        procedure_name="HoldoutNameAlpha",
        baseline_source=(
            "/* Holdout procedure name control. */\r\n"
            "PROCEDURE HoldoutNameAlpha:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Holdout procedure name control. */\r\n"
            "PROCEDURE HoldoutNameBeta:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
)


OPCODE_BOUNDARY_HOLDOUT_EXPERIMENTS = (
    ControlledExperiment(
        identifier="repeat_count_holdout",
        construct="REPEAT count holdout",
        procedure_name="BoundaryRepeatCount",
        baseline_source=(
            "/* Boundary repeat count holdout. */\r\n"
            "PROCEDURE BoundaryRepeatCount:\r\n"
            "  REPEAT:\r\n"
            "    LEAVE.\r\n"
            "  END.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Boundary repeat count holdout. */\r\n"
            "PROCEDURE BoundaryRepeatCount:\r\n"
            "  REPEAT:\r\n"
            "    LEAVE.\r\n"
            "  END.\r\n"
            "  REPEAT:\r\n"
            "    LEAVE.\r\n"
            "  END.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledExperiment(
        identifier="repeat_body_control_holdout",
        construct="REPEAT body control holdout",
        procedure_name="BoundaryRepeatBody",
        baseline_source=(
            "/* Boundary repeat body control holdout. */\r\n"
            "PROCEDURE BoundaryRepeatBody:\r\n"
            "  REPEAT:\r\n"
            "    LEAVE.\r\n"
            "  END.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Boundary repeat body control holdout. */\r\n"
            "PROCEDURE BoundaryRepeatBody:\r\n"
            "  REPEAT:\r\n"
            "    NEXT.\r\n"
            "  END.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledExperiment(
        identifier="repeat_count_step_holdout",
        construct="REPEAT count step holdout",
        procedure_name="BoundaryRepeatCountStep",
        baseline_source=(
            "/* Boundary repeat count step holdout. */\r\n"
            "PROCEDURE BoundaryRepeatCountStep:\r\n"
            "  REPEAT:\r\n"
            "    LEAVE.\r\n"
            "  END.\r\n"
            "  REPEAT:\r\n"
            "    LEAVE.\r\n"
            "  END.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Boundary repeat count step holdout. */\r\n"
            "PROCEDURE BoundaryRepeatCountStep:\r\n"
            "  REPEAT:\r\n"
            "    LEAVE.\r\n"
            "  END.\r\n"
            "  REPEAT:\r\n"
            "    LEAVE.\r\n"
            "  END.\r\n"
            "  REPEAT:\r\n"
            "    LEAVE.\r\n"
            "  END.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledExperiment(
        identifier="repeat_header_option_holdout",
        construct="REPEAT header option holdout",
        procedure_name="BoundaryRepeatHeader",
        baseline_source=(
            "/* Boundary repeat header option holdout. */\r\n"
            "PROCEDURE BoundaryRepeatHeader:\r\n"
            "  REPEAT:\r\n"
            "    LEAVE.\r\n"
            "  END.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Boundary repeat header option holdout. */\r\n"
            "PROCEDURE BoundaryRepeatHeader:\r\n"
            "  REPEAT ON ERROR UNDO, LEAVE:\r\n"
            "    LEAVE.\r\n"
            "  END.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledExperiment(
        identifier="repeat_comment_control_holdout",
        construct="REPEAT comment control holdout",
        procedure_name="BoundaryRepeatComment",
        baseline_source=(
            "/* Boundary repeat comment control A. */\r\n"
            "PROCEDURE BoundaryRepeatComment:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Boundary repeat comment control B. */\r\n"
            "PROCEDURE BoundaryRepeatComment:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
    ControlledExperiment(
        identifier="repeat_name_control_holdout",
        construct="REPEAT procedure name control holdout",
        procedure_name="BoundaryRepeatNameAlpha",
        baseline_source=(
            "/* Boundary repeat procedure name control. */\r\n"
            "PROCEDURE BoundaryRepeatNameAlpha:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
        variant_source=(
            "/* Boundary repeat procedure name control. */\r\n"
            "PROCEDURE BoundaryRepeatNameBravo:\r\n"
            "  RETURN.\r\n"
            "END PROCEDURE.\r\n"
        ),
    ),
)


_COUNT_DECLARATION = "DEFINE VARIABLE sampleValue AS INTEGER NO-UNDO.\r\n"
_REPEAT_ONE = "  REPEAT:\r\n    LEAVE.\r\n  END.\r\n"
_REPEAT_TWO = _REPEAT_ONE + _REPEAT_ONE
_REPEAT_THREE = _REPEAT_TWO + _REPEAT_ONE
_REPEAT_FOUR = _REPEAT_THREE + _REPEAT_ONE
_REPEAT_NESTED = (
    "  REPEAT:\r\n"
    "    REPEAT:\r\n"
    "      LEAVE.\r\n"
    "    END.\r\n"
    "    LEAVE.\r\n"
    "  END.\r\n"
)
_DO_ONE = "  DO:\r\n    LEAVE.\r\n  END.\r\n"
_DO_TWO = _DO_ONE + _DO_ONE
_DO_NESTED = (
    "  DO:\r\n"
    "    DO:\r\n"
    "      LEAVE.\r\n"
    "    END.\r\n"
    "    LEAVE.\r\n"
    "  END.\r\n"
)
_ASSIGN_ONE = "  ASSIGN sampleValue = 1.\r\n"
_ASSIGN_TWO = _ASSIGN_ONE + "  ASSIGN sampleValue = 2.\r\n"


def _count_source(procedure_name: str, body: str, comment: str) -> str:
    return (
        f"/* {comment} */\r\n"
        + _COUNT_DECLARATION
        + f"PROCEDURE {procedure_name}:\r\n"
        + body
        + "END PROCEDURE.\r\n"
    )


def _count_experiment(
    identifier: str,
    construct: str,
    procedure_name: str,
    baseline_body: str,
    variant_body: str,
    *,
    variant_procedure_name: str | None = None,
    baseline_comment: str | None = None,
    variant_comment: str | None = None,
    source_stem: str | None = None,
) -> ControlledExperiment:
    comment = baseline_comment or f"Count matrix {identifier}."
    return ControlledExperiment(
        identifier=identifier,
        construct=construct,
        procedure_name=procedure_name,
        baseline_source=_count_source(procedure_name, baseline_body, comment),
        variant_source=_count_source(
            variant_procedure_name or procedure_name,
            variant_body,
            variant_comment or comment,
        ),
        source_stem=source_stem,
    )


OPCODE_COUNT_DERIVATION_EXPERIMENTS = (
    _count_experiment(
        "repeat_count_0_1_derivation",
        "REPEAT count zero to one derivation",
        "CountRepeatDerivation",
        "",
        _REPEAT_ONE,
    ),
    _count_experiment(
        "repeat_count_1_2_derivation",
        "REPEAT count one to two derivation",
        "CountRepeatDerivation",
        _REPEAT_ONE,
        _REPEAT_TWO,
    ),
    _count_experiment(
        "repeat_count_2_3_derivation",
        "REPEAT count two to three derivation",
        "CountRepeatDerivation",
        _REPEAT_TWO,
        _REPEAT_THREE,
    ),
    _count_experiment(
        "repeat_sequential_nested_derivation",
        "REPEAT sequential to nested derivation",
        "CountRepeatDerivation",
        _REPEAT_TWO,
        _REPEAT_NESTED,
    ),
    _count_experiment(
        "do_count_0_1_derivation",
        "DO count zero to one derivation",
        "CountDoDerivation",
        "",
        _DO_ONE,
    ),
    _count_experiment(
        "do_count_1_2_derivation",
        "DO count one to two derivation",
        "CountDoDerivation",
        _DO_ONE,
        _DO_TWO,
    ),
    _count_experiment(
        "do_sequential_nested_derivation",
        "DO sequential to nested derivation",
        "CountDoDerivation",
        _DO_TWO,
        _DO_NESTED,
    ),
    _count_experiment(
        "assign_count_0_1_derivation",
        "ASSIGN count zero to one derivation",
        "CountAssignDerivation",
        "",
        _ASSIGN_ONE,
    ),
    _count_experiment(
        "assign_count_1_2_derivation",
        "ASSIGN count one to two derivation",
        "CountAssignDerivation",
        _ASSIGN_ONE,
        _ASSIGN_TWO,
    ),
)


OPCODE_COUNT_HOLDOUT_EXPERIMENTS = (
    _count_experiment(
        "repeat_count_1_2_holdout",
        "REPEAT count one to two holdout",
        "CountRepeatHoldout",
        _REPEAT_ONE,
        _REPEAT_TWO,
    ),
    _count_experiment(
        "do_count_1_2_holdout",
        "DO count one to two holdout",
        "CountDoHoldout",
        _DO_ONE,
        _DO_TWO,
    ),
    _count_experiment(
        "assign_count_1_2_holdout",
        "ASSIGN count one to two holdout",
        "CountAssignHoldout",
        _ASSIGN_ONE,
        _ASSIGN_TWO,
    ),
    _count_experiment(
        "count_comment_control_holdout",
        "count comment control holdout",
        "CountCommentHoldout",
        "  RETURN.\r\n",
        "  RETURN.\r\n",
        baseline_comment="Count control A.",
        variant_comment="Count control B.",
    ),
    _count_experiment(
        "count_whitespace_control_holdout",
        "count whitespace control holdout",
        "CountWhitespaceHoldout",
        "  RETURN.\r\n",
        "    RETURN.\r\n",
    ),
    _count_experiment(
        "count_name_control_holdout",
        "count procedure name control holdout",
        "CountNameHoldoutAlpha",
        "  RETURN.\r\n",
        "  RETURN.\r\n",
        variant_procedure_name="CountNameHoldoutBravo",
    ),
)


_ALIGNED_COUNT_COMMENT = "Count matrix aligned profile."


OPCODE_COUNT_ALIGNED_DERIVATION_EXPERIMENTS = (
    _count_experiment(
        "repeat_count_aligned_1_2_derivation",
        "REPEAT count one to two aligned derivation",
        "CountRepeatAligned",
        _REPEAT_ONE,
        _REPEAT_TWO,
        baseline_comment=_ALIGNED_COUNT_COMMENT,
        source_stem="repeat_count_aligned",
    ),
)


OPCODE_COUNT_ALIGNED_HOLDOUT_EXPERIMENTS = (
    _count_experiment(
        "repeat_count_aligned_3_4_holdout",
        "REPEAT count three to four aligned holdout",
        "CountRepeatAligned",
        _REPEAT_THREE,
        _REPEAT_FOUR,
        baseline_comment=_ALIGNED_COUNT_COMMENT,
        source_stem="repeat_count_aligned",
    ),
)


OPCODE_COUNT_PATH_MATRIX_CASES = (
    ("count-one", 1, _REPEAT_ONE),
    ("count-two", 2, _REPEAT_TWO),
)
OPCODE_COUNT_PATH_MATRIX_HOLDOUT_CASES = (
    ("count-three", 3, _REPEAT_THREE),
    ("count-four", 4, _REPEAT_FOUR),
)
OPCODE_COUNT_PATH_MATRIX_ROOTS = ("path-a", "path-b")


_FIXED_EXPERIMENT_CONTROL = (
    "PROCEDURE FixedExperimentControl:\r\n"
    "  RETURN.\r\n"
    "END PROCEDURE.\r\n"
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


_ASSIGN_INSTRUCTION_PATH_DERIVATION_IDS = frozenset(
    {
        "assign_instruction_one_alpha",
        "assign_instruction_one_beta",
        "assign_instruction_two_ab",
        "assign_instruction_two_ba",
        "assign_instruction_two_swap",
        "assign_instruction_two_target_swap",
    }
)

ASSIGN_INSTRUCTION_PATH_DERIVATION_CASES = tuple(
    case
    for case in ASSIGN_INSTRUCTION_DERIVATION_CASES
    if case.case_id in _ASSIGN_INSTRUCTION_PATH_DERIVATION_IDS
)

ASSIGN_INSTRUCTION_PATH_DERIVATION_COMPARISONS = tuple(
    dict(item)
    for item in ASSIGN_INSTRUCTION_COMPARISONS
    if item["comparison_id"]
    in {
        "procedure_alpha_beta",
        "order_ab_ba",
        "operand_ab_swap",
        "target_ab_target_swap",
    }
)


ASSIGN_INSTRUCTION_PATH_HOLDOUT_CASES = (
    _assign_instruction_case(
        "assign_instruction_path_h1_one_alpha_c513",
        "holdout",
        "procedure",
        alpha_operations=(("sampleC", 513),),
    ),
    _assign_instruction_case(
        "assign_instruction_path_h2_one_beta_c513",
        "holdout",
        "procedure",
        beta_operations=(("sampleC", 513),),
    ),
    _assign_instruction_case(
        "assign_instruction_path_h3_two_cd",
        "holdout",
        "order",
        alpha_operations=(("sampleC", 513), ("sampleD", 769)),
    ),
    _assign_instruction_case(
        "assign_instruction_path_h4_two_dc",
        "holdout",
        "order",
        alpha_operations=(("sampleD", 769), ("sampleC", 513)),
    ),
    _assign_instruction_case(
        "assign_instruction_path_h5_two_operand_swap",
        "holdout",
        "operand",
        alpha_operations=(("sampleC", 769), ("sampleD", 513)),
    ),
    _assign_instruction_case(
        "assign_instruction_path_h6_two_target_swap",
        "holdout",
        "target",
        alpha_operations=(("sampleD", 513), ("sampleC", 769)),
    ),
)

ASSIGN_INSTRUCTION_PATH_HOLDOUT_COMPARISONS = (
    {
        "comparison_id": "holdout_procedure_alpha_beta",
        "left_case": "assign_instruction_path_h1_one_alpha_c513",
        "right_case": "assign_instruction_path_h2_one_beta_c513",
        "axis": "procedure",
        "role": "holdout",
    },
    {
        "comparison_id": "holdout_order_cd_dc",
        "left_case": "assign_instruction_path_h3_two_cd",
        "right_case": "assign_instruction_path_h4_two_dc",
        "axis": "order",
        "role": "holdout",
    },
    {
        "comparison_id": "holdout_operand_cd_swap",
        "left_case": "assign_instruction_path_h3_two_cd",
        "right_case": "assign_instruction_path_h5_two_operand_swap",
        "axis": "operand",
        "role": "holdout",
    },
    {
        "comparison_id": "holdout_target_cd_swap",
        "left_case": "assign_instruction_path_h3_two_cd",
        "right_case": "assign_instruction_path_h6_two_target_swap",
        "axis": "target",
        "role": "holdout",
    },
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
    experiments: tuple[ControlledExperiment, ...] | None = None,
    manifest_format: str = "controlled-abl-experiments-v1",
    manifest_claim: str = "Paired inputs for controlled compilation; not recovered output.",
) -> dict[str, object]:
    """Write paired baseline/variant sources; compilation remains opt-in."""
    assert_safe_output_directory(output_directory, corpus_directory)
    baseline_directory = output_directory / "baseline"
    variant_directory = output_directory / "variant"
    baseline_directory.mkdir(parents=True, exist_ok=True)
    variant_directory.mkdir(parents=True, exist_ok=True)
    experiment_set = EXPERIMENTS if experiments is None else experiments
    manifest_experiments: list[dict[str, str]] = []
    for experiment in experiment_set:
        baseline_source = _FIXED_EXPERIMENT_CONTROL + experiment.baseline_source
        variant_source = _FIXED_EXPERIMENT_CONTROL + experiment.variant_source
        source_stem = experiment.source_stem or experiment.identifier
        baseline = baseline_directory / f"{source_stem}.p"
        variant = variant_directory / f"{source_stem}.p"
        write_reconstructed_source(baseline, baseline_source)
        write_reconstructed_source(variant, variant_source)
        manifest_experiments.append(
            {
                "identifier": experiment.identifier,
                "construct": experiment.construct,
                "procedure_name": experiment.procedure_name,
                "baseline_source": f"baseline/{baseline.name}",
                "variant_source": f"variant/{variant.name}",
                "baseline_sha256": _source_sha256(baseline_source),
                "variant_sha256": _source_sha256(variant_source),
            }
        )
    manifest = {
        "format": manifest_format,
        "source_encoding": "cp850",
        "claim": manifest_claim,
        "fixed_control_procedure": "FixedExperimentControl",
        "experiments": manifest_experiments,
    }
    _write_manifest(output_directory, manifest)
    return manifest


def write_opcode_count_path_matrix(
    output_directory: Path,
    *,
    corpus_directory: Path = Path("referencias"),
    cases: tuple[tuple[str, int, str], ...] | None = None,
    phase: str = "derivation",
) -> dict[str, object]:
    """Write source snapshots for the count-by-source-path confound matrix."""
    assert_safe_output_directory(output_directory, corpus_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    selected_cases = OPCODE_COUNT_PATH_MATRIX_CASES if cases is None else cases
    source_snapshots: list[dict[str, object]] = []
    cells: list[dict[str, object]] = []
    for path_label in OPCODE_COUNT_PATH_MATRIX_ROOTS:
        compile_source = Path(path_label) / "repeat_count_path_matrix.p"
        for count_label, count, source in selected_cases:
            full_source = _FIXED_EXPERIMENT_CONTROL + source
            snapshot = Path("source-snapshots") / path_label / f"{count_label}.p"
            snapshot_path = output_directory / snapshot
            write_reconstructed_source(snapshot_path, full_source)
            source_sha256 = _source_sha256(full_source)
            source_snapshots.append(
                {
                    "path_label": path_label,
                    "count_label": count_label,
                    "count": count,
                    "path": snapshot.as_posix(),
                    "sha256": source_sha256,
                }
            )
            cells.append(
                {
                    "cell_id": f"{path_label}/{count_label}",
                    "path_label": path_label,
                    "count_label": count_label,
                    "count": count,
                    "compile_source": compile_source.as_posix(),
                    "source_snapshot": snapshot.as_posix(),
                    "source_sha256": source_sha256,
                }
            )
    manifest = {
        "format": "controlled-abl-opcode-count-path-matrix-v1",
        "source_encoding": "cp850",
        "claim": "Count-by-source-path control matrix; not recovered output.",
        "fixed_control_procedure": "FixedExperimentControl",
        "procedure_name": "CountRepeatAligned",
        "source_stem": "repeat_count_path_matrix",
        "roots": list(OPCODE_COUNT_PATH_MATRIX_ROOTS),
        "counts": [
            {"label": label, "count": count, "source_sha256": _source_sha256(_FIXED_EXPERIMENT_CONTROL + source)}
            for label, count, source in selected_cases
        ],
        "source_snapshots": source_snapshots,
        "cells": cells,
        "repeats": 2,
        "phase": phase,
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


def write_assign_instruction_path_matrix(
    output_directory: Path,
    *,
    cases: tuple[AssignInstructionCase, ...],
    comparisons: tuple[dict[str, object], ...],
    phase: str,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Write ASSIGN pairs intended to share one compile-time source path."""
    if phase not in {"derivation", "holdout"}:
        raise ValueError("phase must be derivation or holdout")
    assert_safe_output_directory(output_directory, corpus_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    case_ids = {case.case_id for case in cases}
    if len(case_ids) != len(cases):
        raise ValueError("ASSIGN path matrix case IDs must be unique")
    for comparison in comparisons:
        if comparison.get("left_case") not in case_ids or comparison.get("right_case") not in case_ids:
            raise ValueError("ASSIGN path matrix comparison references an unknown case")

    manifest_cases: list[dict[str, object]] = []
    for case in cases:
        source_path = output_directory / "source-snapshots" / f"{case.case_id}.p"
        write_reconstructed_source(source_path, case.source)
        manifest_case = _assign_instruction_manifest_case(case, source_path)
        manifest_case["source_file"] = source_path.relative_to(output_directory).as_posix()
        manifest_cases.append(manifest_case)
    manifest = {
        "format": "controlled-abl-assign-instruction-path-matrix-v1",
        "source_encoding": "cp850",
        "claim": "Same-source-path ASSIGN differential inputs; sources are not recovered output.",
        "oracle_policy": {
            "sidecars": ["RCODE-INFO", "LISTING", "XREF", "DEBUG-LIST"],
            "use": "audit-only",
            "parser_input": "r-code-only",
        },
        "source_stem": "program",
        "compile_modes": ["normal", "min-size"],
        "repeats_per_batch": 5,
        "batches": 2,
        "phase": phase,
        "cases": manifest_cases,
        "comparisons": [dict(item) for item in comparisons],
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
