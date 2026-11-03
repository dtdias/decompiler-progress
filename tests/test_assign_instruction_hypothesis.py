import unittest
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from progress_decompiler import cli
from progress_decompiler.assign_instruction_hypothesis import (
    EXPECTED_COMPARISONS,
    _survival_status,
    analyze_assign_instruction_report,
    build_frozen_rule,
    locate_frame,
)
from progress_decompiler.literal_hypothesis import profile_fingerprint
from progress_decompiler.openedge import assign_instruction_driver_source


class AssignInstructionHypothesisTests(unittest.TestCase):
    def test_driver_modes_are_explicit(self) -> None:
        normal = assign_instruction_driver_source("normal")
        minimum = assign_instruction_driver_source("min-size")

        self.assertNotIn("MIN-SIZE = TRUE", normal)
        self.assertEqual(2, minimum.count("MIN-SIZE = TRUE"))
        with self.assertRaises(ValueError):
            assign_instruction_driver_source("unknown")

    def test_profile_fingerprint_distinguishes_compile_mode(self) -> None:
        base = {
            "openedge_version": "test",
            "executable_sha256": "a" * 64,
            "driver_sha256": "b" * 64,
            "flags": ["-b"],
            "platform": "test",
        }
        normal = {**base, "compile_mode": "normal"}
        minimum = {**base, "compile_mode": "min-size"}

        self.assertNotEqual(profile_fingerprint(normal), profile_fingerprint(minimum))
        self.assertEqual(profile_fingerprint(base), profile_fingerprint({**base}))

    def test_missing_frame_controls_stay_inconclusive(self) -> None:
        report = {
            "manifest": {"comparisons": []},
            "mode_reports": {},
        }

        evidence = analyze_assign_instruction_report(report)

        self.assertEqual("inconclusive", evidence["status"])
        self.assertEqual(12, len(evidence["rejection_reasons"]))
        self.assertIn("execution matrix is incomplete", evidence["rejection_reasons"])
        self.assertEqual("not_identified", evidence["opcode"])

    def test_partial_min_size_support_stays_inconclusive(self) -> None:
        anchor = {
            "status": "unique",
            "match_mode": "independent",
            "before_hex": "4142",
            "after_hex": "4344",
            "length": 2,
        }
        span = {
            "classification": "anchored_candidate",
            "left_span": {"start": 10, "end": 12},
            "removed_hex": "0102",
            "added_hex": "0304",
            "anchor": anchor,
        }
        normal = {
            "classification": "observed",
            "cross_pair_support": 100,
            "required_cross_pair_support": 100,
            "stable_delta_spans": [span],
        }
        minimum = {
            "classification": "observed",
            "cross_pair_support": 99,
            "required_cross_pair_support": 100,
            "stable_delta_spans": [span],
        }

        self.assertEqual("inconclusive", _survival_status(normal, minimum)["status"])

    def test_incomplete_execution_matrix_cannot_support_evidence(self) -> None:
        evidence = analyze_assign_instruction_report(
            {
                "execution": {
                    "scheduled_slots": 160,
                    "accepted_observations": 159,
                    "complete": False,
                },
                "manifest": {"comparisons": []},
                "mode_reports": {},
            }
        )

        self.assertEqual("inconclusive", evidence["status"])
        self.assertIn("execution matrix is incomplete", evidence["rejection_reasons"])

    def test_partial_report_exposes_supported_axes_without_upgrading_gate(self) -> None:
        comparisons = [
            {
                "comparison_id": comparison_id,
                "left_case": left_case,
                "right_case": right_case,
                "axis": axis,
                "role": role,
            }
            for comparison_id, (left_case, right_case, axis, role) in EXPECTED_COMPARISONS.items()
        ]
        span = {
            "classification": "anchored_candidate",
            "left_span": {"start": 10, "end": 12},
            "removed_hex": "0102",
            "added_hex": "0304",
            "anchor": {
                "status": "unique",
                "match_mode": "independent",
                "before_hex": "4142",
                "after_hex": "4344",
                "length": 2,
            },
        }
        normal_deltas = [
            {
                "comparison_id": comparison["comparison_id"],
                "classification": "observed" if comparison["axis"] == "procedure" else "inconclusive",
                "cross_pair_support": 100 if comparison["axis"] == "procedure" else 0,
                "required_cross_pair_support": 100,
                "stable_delta_spans": [span] if comparison["axis"] == "procedure" else [],
            }
            for comparison in comparisons
        ]
        minimum_deltas = [
            {
                **delta,
                "min_size_marker": True,
            }
            for delta in normal_deltas
        ]

        evidence = analyze_assign_instruction_report(
            {
                "manifest": {"comparisons": comparisons},
                "mode_reports": {
                    "normal": {"case_deltas": normal_deltas},
                    "min-size": {"case_deltas": minimum_deltas},
                },
            }
        )

        self.assertEqual("inconclusive", evidence["status"])
        self.assertEqual(["procedure"], evidence["supported_axes"])
        self.assertEqual(["procedure"], evidence["normal_supported_axes"])
        self.assertEqual(1, len(evidence["supported_candidate_fields"]))
        self.assertEqual("not_identified", evidence["opcode"])
        self.assertEqual("supported", evidence["profile_gates"]["normal"]["required_axes"]["procedure"])
        self.assertEqual("inconclusive", evidence["profile_gates"]["normal"]["shape_gate"])
        self.assertEqual("blocked", evidence["profile_gates"]["normal"]["decoder_gate"])

    def test_controls_require_anchored_evidence_in_both_modes(self) -> None:
        comparisons = [
            {
                "comparison_id": comparison_id,
                "left_case": left_case,
                "right_case": right_case,
                "axis": axis,
                "role": role,
            }
            for comparison_id, (left_case, right_case, axis, role) in EXPECTED_COMPARISONS.items()
        ]
        normal_deltas = [
            {
                "comparison_id": comparison["comparison_id"],
                "classification": "observed",
                "cross_pair_support": 100,
                "required_cross_pair_support": 100,
                "stable_delta_spans": [],
            }
            for comparison in comparisons
        ]
        minimum_deltas = [
            {
                **delta,
                "classification": "inconclusive" if delta["comparison_id"] == "declaration_ab_reordered" else "observed",
            }
            for delta in normal_deltas
        ]

        evidence = analyze_assign_instruction_report(
            {
                "manifest": {"comparisons": comparisons},
                "mode_reports": {
                    "normal": {"case_deltas": normal_deltas},
                    "min-size": {"case_deltas": minimum_deltas},
                },
            }
        )

        self.assertEqual("inconclusive", evidence["status"])
        self.assertIn("min-size declaration control is not fully anchored", evidence["rejection_reasons"])

    def test_freeze_recomputes_evidence_before_accepting_report(self) -> None:
        report = {
            "result_class": "metadata",
            "instruction_evidence": {"status": "supported", "candidate_fields": []},
            "manifest": {"comparisons": [], "cases": []},
        }

        with self.assertRaises(ValueError):
            build_frozen_rule(report, "evidence-sha", {"cases": []})

    def test_locator_returns_all_matches_for_ambiguous_frame(self) -> None:
        field = {
            "locator": {
                "before_hex": "41424344",
                "after_hex": "5758595a",
                "gap_length_bytes": 2,
            }
        }
        data = b"ABCD\x01\x02WXYZABCD\x03\x04WXYZ"

        matches = locate_frame(data, field)

        self.assertEqual(2, len(matches))

    def test_locator_uses_independent_side_gap_lengths(self) -> None:
        field = {
            "locator": {
                "before_hex": "4142",
                "after_hex": "4344",
                "left_gap_length_bytes": 2,
                "right_gap_length_bytes": 1,
            }
        }

        self.assertEqual([(2, b"12")], locate_frame(b"AB12CD", field, side="left"))
        self.assertEqual([(2, b"X")], locate_frame(b"ABXCD", field, side="right"))

    def test_cli_returns_failure_for_unsupported_frame_holdout(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            argv = [
                "progress-decompiler",
                "--validate-assign-instruction-holdouts",
                str(root / "holdouts"),
                "--assign-instruction-rule",
                str(root / "rule.json"),
                "--assign-instruction-rule-sha256",
                "rule-sha",
                "--openedge-executable",
                str(root / "progres.exe"),
                "--openedge-dlc",
                str(root / "dlc"),
                "--openedge-wrkdir",
                str(root / "wrkdir"),
                "--output",
                str(root / "report.json"),
                "--corpus",
                str(root / "corpus"),
            ]
            with patch.object(
                cli,
                "run_assign_instruction_holdouts",
                return_value={"summary": {"status": "inconclusive_locator"}},
            ), patch.object(cli, "write_json_report"), patch.object(sys, "argv", argv):
                self.assertEqual(2, cli.main())
