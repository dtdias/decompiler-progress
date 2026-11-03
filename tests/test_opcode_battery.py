import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

from progress_decompiler.opcode_battery import (
    analyze_retained_openedge_report,
    freeze_opcode_candidate,
    validate_opcode_holdout,
)
from progress_decompiler.segments import RCODE_MAGIC, segment_byte_evidence


class OpcodeBatteryTests(unittest.TestCase):
    @staticmethod
    def _rcode(fill: int) -> bytes:
        data = bytearray(320)
        data[:4] = RCODE_MAGIC
        data[0x38 : 0x3C] = (112).to_bytes(4, "little")
        table = (160, 176, 192, 160, 16, 16, 16, 0)
        for index, value in enumerate(table):
            data[112 + index * 4 : 116 + index * 4] = value.to_bytes(4, "little")
        data[144:156] = b"\x01\x00\x00\x00\xf0\x00\x00\x00\x10\x00\x00\x00"
        data[244:248] = b"\x11\x12\x13\x14"
        data[248] = fill
        data[249:253] = b"\x15\x16\x17\x18"
        return bytes(data)

    def _write_fixture_report(
        self,
        root: Path,
        *,
        ambiguous: bool = False,
        inventory_drift: bool = False,
        source_marker: str = "fixture",
        extra_experiment_identifiers: tuple[str, ...] = (),
    ) -> Path:
        runs: dict[str, list[dict[str, object]]] = {}
        for side, fill in (("baseline", 1), ("variant", 2)):
            runs[side] = []
            for repeat in (1, 2):
                data = bytearray(self._rcode(fill))
                if ambiguous:
                    data[240:256] = bytes([fill]) * 16
                if inventory_drift and side == "baseline" and repeat == 2:
                    data[152:156] = (15).to_bytes(4, "little")
                data = bytes(data)
                path = root / "raw-artifacts" / side / f"repeat-{repeat}" / "program.r"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                runs[side].append(
                    {
                        "status": "compiled",
                        "artifacts": {
                            "status": "retained",
                            "r_code": {
                                "path": f"raw-artifacts/{side}/repeat-{repeat}/program.r",
                                "size": len(data),
                                "sha256": hashlib.sha256(data).hexdigest(),
                            },
                            "segment_evidence": json.loads(
                                json.dumps(segment_byte_evidence(data))
                            ),
                        },
                    }
                )
        source_manifest = {
            "format": "controlled-abl-opcode-holdouts-v1",
            "source_encoding": "cp850",
            "fixed_control_procedure": "FixedExperimentControl",
            "experiments": [],
        }
        source_identities: dict[str, str] = {}
        for side, label in (("baseline", "baseline"), ("variant", "variant")):
            source_path = root / "sources" / side / "assign.p"
            source_path.parent.mkdir(parents=True, exist_ok=True)
            source_data = f"/* {source_marker} {label} */\n".encode("cp850")
            source_path.write_bytes(source_data)
            source_identities[side] = hashlib.sha256(source_data).hexdigest()
        source_manifest["experiments"].append(
            {
                "identifier": "assign",
                "construct": "ASSIGN",
                "procedure_name": "ExperimentAssign",
                "baseline_source": "sources/baseline/assign.p",
                "variant_source": "sources/variant/assign.p",
                "baseline_sha256": source_identities["baseline"],
                "variant_sha256": source_identities["variant"],
            }
        )
        extra_experiments: list[dict[str, object]] = []
        for identifier in extra_experiment_identifiers:
            control_runs: dict[str, list[dict[str, object]]] = {}
            for side in ("baseline", "variant"):
                control_runs[side] = []
                for repeat in (1, 2):
                    data = self._rcode(1)
                    path = root / "raw-artifacts" / identifier / side / f"repeat-{repeat}" / "program.r"
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
                    control_runs[side].append(
                        {
                            "status": "compiled",
                            "artifacts": {
                                "status": "retained",
                                "r_code": {
                                    "path": f"raw-artifacts/{identifier}/{side}/repeat-{repeat}/program.r",
                                    "size": len(data),
                                    "sha256": hashlib.sha256(data).hexdigest(),
                                },
                                "segment_evidence": json.loads(
                                    json.dumps(segment_byte_evidence(data))
                                ),
                            },
                        }
                    )
            source_identities = {}
            for side in ("baseline", "variant"):
                source_path = root / "sources" / identifier / side / "control.p"
                source_path.parent.mkdir(parents=True, exist_ok=True)
                source_data = f"/* {source_marker} {identifier} {side} */\n".encode("cp850")
                source_path.write_bytes(source_data)
                source_identities[side] = hashlib.sha256(source_data).hexdigest()
            source_manifest["experiments"].append(
                {
                    "identifier": identifier,
                    "construct": "CONTROL",
                    "procedure_name": "FixedExperimentControl",
                    "baseline_source": f"sources/{identifier}/baseline/control.p",
                    "variant_source": f"sources/{identifier}/variant/control.p",
                    "baseline_sha256": source_identities["baseline"],
                    "variant_sha256": source_identities["variant"],
                }
            )
            extra_experiments.append(
                {
                    "identifier": identifier,
                    "construct": "CONTROL",
                    "runs": control_runs,
                }
            )
        report_path = root / "report.json"
        report_path.write_text(
            json.dumps(
                {
                    "openedge": {
                        "executable": sys.executable,
                        "dlc": "fixture-dlc",
                        "wrkdir": "fixture-wrkdir",
                        "timeout_seconds": 120,
                    },
                    "manifest": source_manifest,
                    "experiments": [
                        {
                            "identifier": "assign",
                            "construct": "ASSIGN",
                            "runs": runs,
                        }
                    ] + extra_experiments,
                }
            ),
            encoding="utf-8",
        )
        return report_path

    def test_analyzes_retained_pairs_and_verifies_hashes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runs: dict[str, list[dict[str, object]]] = {}
            for side, fill in (("baseline", 1), ("variant", 2)):
                runs[side] = []
                for repeat in (1, 2):
                    data = self._rcode(fill)
                    path = root / "raw-artifacts" / side / f"repeat-{repeat}" / "program.r"
                    path.parent.mkdir(parents=True)
                    path.write_bytes(data)
                    identity = {
                        "path": f"raw-artifacts/{side}/repeat-{repeat}/program.r",
                        "size": len(data),
                        "sha256": hashlib.sha256(data).hexdigest(),
                    }
                    runs[side].append(
                        {
                            "status": "compiled",
                            "artifacts": {
                                "status": "retained",
                                "r_code": identity,
                                "segment_evidence": json.loads(
                                    json.dumps(segment_byte_evidence(data))
                                ),
                            },
                        }
                    )
            report_path = root / "report.json"
            report_path.write_text(
                json.dumps(
                    {
                        "experiments": [
                            {
                                "identifier": "assign",
                                "construct": "ASSIGN",
                                "runs": runs,
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            result = analyze_retained_openedge_report(report_path, artifact_root=root)

        self.assertTrue(result["complete"])
        self.assertEqual(4, result["summary"]["compiled_runs"])
        self.assertEqual(4, result["summary"]["retained_runs"])
        self.assertEqual("observed", result["experiments"][0]["comparison"]["status"])
        self.assertEqual(4, result["experiments"][0]["comparison"]["common_range_count"])
        self.assertEqual(
            "candidate in directory:1 action-code range",
            result["next_probe"]["decision"],
        )

    def test_hash_mismatch_is_not_admitted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture_report(root)
            artifact = root / "raw-artifacts" / "baseline" / "repeat-1" / "program.r"
            artifact.write_bytes(artifact.read_bytes()[:-1] + b"\xff")

            result = analyze_retained_openedge_report(report_path, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertEqual(3, result["summary"]["retained_runs"])
        self.assertEqual(0, result["summary"]["action_code_candidate_count"])
        self.assertIn("sha256-mismatch", {item["reason"] for item in result["errors"]})

    def test_missing_segment_evidence_is_not_admitted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture_report(root)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            del report["experiments"][0]["runs"]["variant"][0]["artifacts"]["segment_evidence"]
            report_path.write_text(json.dumps(report), encoding="utf-8")

            result = analyze_retained_openedge_report(report_path, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertEqual(3, result["summary"]["retained_runs"])
        self.assertEqual(0, result["summary"]["action_code_candidate_count"])
        self.assertIn("segment-evidence-missing", {item["reason"] for item in result["errors"]})

    def test_unexpected_repeat_count_is_not_admitted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture_report(root)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report["experiments"][0]["runs"]["baseline"].pop()
            report_path.write_text(json.dumps(report), encoding="utf-8")

            result = analyze_retained_openedge_report(report_path, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertEqual(3, result["summary"]["retained_runs"])
        self.assertEqual(0, result["summary"]["action_code_candidate_count"])
        self.assertIn("unexpected-repeat-count", {item["reason"] for item in result["errors"]})

    def test_duplicate_retained_path_is_not_admitted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture_report(root)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            variant_runs = report["experiments"][0]["runs"]["variant"]
            variant_runs[1]["artifacts"]["r_code"]["path"] = variant_runs[0]["artifacts"]["r_code"]["path"]
            report_path.write_text(json.dumps(report), encoding="utf-8")

            result = analyze_retained_openedge_report(report_path, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertEqual(3, result["summary"]["retained_runs"])
        self.assertEqual(0, result["summary"]["action_code_candidate_count"])
        self.assertIn("duplicate-retained-path", {item["reason"] for item in result["errors"]})

    def test_inventory_drift_is_not_admitted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture_report(root, inventory_drift=True)

            result = analyze_retained_openedge_report(report_path, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertEqual(4, result["summary"]["retained_runs"])
        self.assertEqual(0, result["summary"]["action_code_candidate_count"])
        self.assertIn(
            "incompatible-range-inventory",
            {item["reason"] for item in result["errors"]},
        )

    def test_ambiguous_anchor_stays_without_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture_report(root, ambiguous=True)

            result = analyze_retained_openedge_report(report_path, artifact_root=root)

        self.assertTrue(result["complete"])
        self.assertEqual(0, result["summary"]["action_code_candidate_count"])
        self.assertEqual(
            "no candidate in directory:1 action-code range",
            result["next_probe"]["decision"],
        )

    def test_freeze_and_validate_candidate_require_exact_holdout_shape(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rule_path, analysis_path, holdout_analysis_path, _ = self._build_disjoint_fixture(root)
            rule = json.loads(rule_path.read_text(encoding="utf-8"))
            rule_sha256 = hashlib.sha256(rule_path.read_bytes()).hexdigest()
            validation = validate_opcode_holdout(
                rule_path,
                holdout_analysis_path,
                expected_rule_sha256=rule_sha256,
            )

            rule["candidate"]["candidate"]["added_hex"] = "ff"
            rule_path.write_text(json.dumps(rule), encoding="utf-8")
            rejected = validate_opcode_holdout(
                rule_path,
                holdout_analysis_path,
                expected_rule_sha256=rule_sha256,
            )
            self.assertEqual(
                len(analysis_path.read_bytes()),
                rule["derivation"]["analysis_size"],
            )

        self.assertEqual("pass", validation["status"])
        self.assertEqual("open", validation["candidate_gate"])
        self.assertEqual("blocked", validation["decoder_gate"])
        self.assertEqual("inconclusive", rejected["status"])
        self.assertIn(
            "holdout-candidate-shape-mismatch",
            {item["reason"] for item in rejected["errors"]},
        )

    def _build_disjoint_fixture(
        self,
        root: Path,
    ) -> tuple[Path, Path, Path, Path]:
        derivation_root = root / "derivation"
        holdout_root = root / "holdout"
        report_path = self._write_fixture_report(
            derivation_root,
            source_marker="derivation",
        )
        holdout_report_path = self._write_fixture_report(
            holdout_root,
            source_marker="holdout",
            extra_experiment_identifiers=("control",),
        )
        analysis = analyze_retained_openedge_report(report_path, artifact_root=derivation_root)
        holdout_analysis = analyze_retained_openedge_report(
            holdout_report_path,
            artifact_root=holdout_root,
        )
        analysis_path = derivation_root / "analysis.json"
        analysis_path.write_text(json.dumps(analysis), encoding="utf-8")
        holdout_analysis_path = holdout_root / "analysis.json"
        holdout_analysis_path.write_text(json.dumps(holdout_analysis), encoding="utf-8")
        rule = freeze_opcode_candidate(
            analysis_path,
            holdout_identifier="assign",
            control_identifiers=("control",),
        )
        rule_path = root / "rule.json"
        rule_path.write_text(json.dumps(rule), encoding="utf-8")
        return rule_path, analysis_path, holdout_analysis_path, holdout_root

    def test_holdout_rejects_reused_derivation_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rule_path, analysis_path, _, _ = self._build_disjoint_fixture(root)
            validation = validate_opcode_holdout(
                rule_path,
                analysis_path,
                expected_rule_sha256=hashlib.sha256(rule_path.read_bytes()).hexdigest(),
            )

        reasons = {item["reason"] for item in validation["errors"]}
        self.assertEqual("inconclusive", validation["status"])
        self.assertIn("derivation-and-holdout-artifact-root-reused", reasons)
        self.assertIn("derivation-and-holdout-source-overlap", reasons)

    def test_holdout_recomputes_retained_analysis(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rule_path, _, holdout_analysis_path, _ = self._build_disjoint_fixture(root)
            holdout_analysis = json.loads(holdout_analysis_path.read_text(encoding="utf-8"))
            holdout_analysis["experiments"][0]["construct"] = "TAMPERED"
            holdout_analysis_path.write_text(json.dumps(holdout_analysis), encoding="utf-8")
            validation = validate_opcode_holdout(
                rule_path,
                holdout_analysis_path,
                expected_rule_sha256=hashlib.sha256(rule_path.read_bytes()).hexdigest(),
            )

        self.assertEqual("inconclusive", validation["status"])
        self.assertIn(
            "holdout-analysis-recompute-mismatch",
            {item["reason"] for item in validation["errors"]},
        )

    def test_holdout_verifies_controlled_source_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rule_path, _, holdout_analysis_path, holdout_root = self._build_disjoint_fixture(root)
            source_path = holdout_root / "sources" / "baseline" / "assign.p"
            source_path.write_bytes(source_path.read_bytes() + b"tampered")
            validation = validate_opcode_holdout(
                rule_path,
                holdout_analysis_path,
                expected_rule_sha256=hashlib.sha256(rule_path.read_bytes()).hexdigest(),
            )

        self.assertEqual("inconclusive", validation["status"])
        self.assertIn(
            "controlled-source-hash-mismatch",
            {item["reason"] for item in validation["errors"]},
        )

    def test_holdout_requires_rule_pin_and_control(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rule_path, _, holdout_analysis_path, _ = self._build_disjoint_fixture(root)
            rule = json.loads(rule_path.read_text(encoding="utf-8"))
            rule["holdout_plan"]["control_experiment_identifiers"] = []
            rule_path.write_text(json.dumps(rule), encoding="utf-8")
            validation = validate_opcode_holdout(rule_path, holdout_analysis_path)

        reasons = {item["reason"] for item in validation["errors"]}
        self.assertEqual("inconclusive", validation["status"])
        self.assertIn("rule-sha256-not-pinned", reasons)
        self.assertIn("holdout-controls-missing", reasons)

    def test_holdout_compares_anchor_identity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rule_path, _, holdout_analysis_path, _ = self._build_disjoint_fixture(root)
            rule = json.loads(rule_path.read_text(encoding="utf-8"))
            rule["candidate"]["candidate"]["anchor"]["after_hex"] = "00"
            rule_path.write_text(json.dumps(rule), encoding="utf-8")
            validation = validate_opcode_holdout(
                rule_path,
                holdout_analysis_path,
                expected_rule_sha256=hashlib.sha256(rule_path.read_bytes()).hexdigest(),
            )

        self.assertEqual("inconclusive", validation["status"])
        self.assertIn(
            "holdout-candidate-shape-mismatch",
            {item["reason"] for item in validation["errors"]},
        )


if __name__ == "__main__":
    unittest.main()
