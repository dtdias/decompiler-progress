"""Controlled ABL samples for evidence-based R-code format research."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path

from .corpus import extract_procedures
from .encoding import write_reconstructed_source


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


def write_controlled_samples(output_directory: Path) -> dict[str, object]:
    """Create CP850 research inputs; compilation remains an explicit external action."""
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
                "source_sha256": sha256(source_path.read_bytes()).hexdigest(),
            }
        )
    manifest = {
        "format": "controlled-abl-samples-v1",
        "source_encoding": "cp850",
        "claim": "Inputs for controlled compilation; not recovered output.",
        "samples": manifest_samples,
    }
    (output_directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return manifest


def write_controlled_experiments(output_directory: Path) -> dict[str, object]:
    """Write paired baseline/variant sources; compilation remains opt-in."""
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
                "baseline_sha256": sha256(baseline.read_bytes()).hexdigest(),
                "variant_sha256": sha256(variant.read_bytes()).hexdigest(),
            }
        )
    manifest = {
        "format": "controlled-abl-experiments-v1",
        "source_encoding": "cp850",
        "claim": "Paired inputs for controlled compilation; not recovered output.",
        "experiments": experiments,
    }
    (output_directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return manifest


def write_stability_experiments(output_directory: Path) -> dict[str, object]:
    """Write single-axis ASSIGN cases for repeat-volatility analysis."""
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
                "source_sha256": sha256(source_path.read_bytes()).hexdigest(),
            }
        )
    manifest = {
        "format": "controlled-abl-stability-v2",
        "source_encoding": "cp850",
        "claim": "Single-axis inputs for volatility analysis; no opcode interpretation.",
        "cases": manifest_cases,
        "comparisons": [dict(item) for item in STABILITY_COMPARISONS],
    }
    (output_directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return manifest


def write_stability_holdout(output_directory: Path) -> dict[str, str]:
    """Write only sealed holdout input; derivation cases are not emitted."""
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
        "source_sha256": sha256(source_path.read_bytes()).hexdigest(),
        "source_encoding": "cp850",
    }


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
