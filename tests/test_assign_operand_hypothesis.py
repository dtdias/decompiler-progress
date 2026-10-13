from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from progress_decompiler import cli
from progress_decompiler.assign_operand_hypothesis import build_frozen_rule, read_frozen_rule, write_rule
from progress_decompiler.openedge import OpenEdgeConfig, run_assign_operand_experiments, run_assign_operand_holdouts
from progress_decompiler.samples import write_assign_operand_holdouts


class AssignOperandHypothesisTests(unittest.TestCase):
    def test_frozen_profile_digest_is_pinned(self) -> None:
        path = (
            Path(__file__).parents[1]
            / "src"
            / "progress_decompiler"
            / "profiles"
            / "openedge_12_2_15_assign_operand_reference_v1.json"
        )

        rule = read_frozen_rule(
            path,
            "5259ada16e14050f504bfddcc727af3237c4b7f5a3c992e0045c6320c54741d6",
        )

        self.assertEqual("frozen-pre-holdout", rule["freeze_state"])
        self.assertEqual(3, len(rule["candidate_fields"]))
        self.assertEqual(20, sum(item["required_observations"] for item in rule["preregistered_holdouts"]))

    def test_derivation_and_blind_holdouts_require_two_factor_mappings(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config = OpenEdgeConfig(Path(sys.executable), root, root, timeout_seconds=10, version="test")
            module = __import__("progress_decompiler.openedge", fromlist=["_compile_one_with_oracles"])
            original = module._compile_one_with_oracles

            def fake_compile(source, driver, config, workdir):
                assignment = source.read_bytes().rsplit(b"ASSIGN ", 1)[1].split(b".", 1)[0]
                target, literal_text = assignment.split(b" = ", 1)
                target_bytes = {
                    b"sampleA": bytes.fromhex("1100"),
                    b"sampleB": bytes.fromhex("2200"),
                    b"sampleC": bytes.fromhex("3300"),
                    b"sampleD": bytes.fromhex("4400"),
                }[target]
                literal_bytes = {
                    101: bytes.fromhex("6500"),
                    257: bytes.fromhex("0101"),
                    513: bytes.fromhex("0102"),
                    769: bytes.fromhex("0103"),
                }[int(literal_text)]
                output = workdir / "rcode"
                output.mkdir(exist_ok=True)
                r_code = output / "program.r"
                data = (
                    b"PREFIX-0123456789ABCDEF-"
                    + target_bytes
                    + b"-TARGET-GAP-"
                    + target_bytes
                    + b"-MIDDLE-abcdefghijklmnop-"
                    + literal_bytes
                    + b"-SUFFIX-zyxwvutsrqponmlk-"
                )
                r_code.write_bytes(data)
                return {
                    "status": "compiled",
                    "return_code": 0,
                    "source": source.name,
                    "r_code": r_code,
                    "r_code_size": len(data),
                    "r_code_sha256": sha256(data).hexdigest(),
                    "oracle_files": {},
                }

            module._compile_one_with_oracles = fake_compile
            try:
                report = run_assign_operand_experiments(root / "derivation", config)
                holdout_manifest = write_assign_operand_holdouts(root / "holdouts")
                rule = build_frozen_rule(report, "evidence-sha", holdout_manifest)
                rule_path = root / "assign-operand-rule.json"
                rule_sha = write_rule(rule_path, rule)
                before = rule_path.read_bytes()
                holdout = run_assign_operand_holdouts(rule_path, rule_sha, root / "holdout-run", config)
                after = rule_path.read_bytes()
            finally:
                module._compile_one_with_oracles = original

        self.assertEqual(80, len(report["runs"]))
        self.assertEqual("supported", report["operand_evidence"]["status"])
        self.assertEqual(3, len(report["operand_evidence"]["candidate_fields"]))
        self.assertEqual("holdout_prediction_supported", holdout["summary"]["status"])
        self.assertEqual(20, holdout["summary"]["matched_observations"])
        self.assertEqual(before, after)

    def test_ambiguous_locator_is_not_supported(self) -> None:
        field = {
            "kind": "literal_operand_reference",
            "start": 0,
            "end_exclusive": 2,
            "width_bytes": 2,
            "locator": {
                "required_match_count": 1,
                "gap_length_bytes": 2,
                "before_hex": "41424344",
                "after_hex": "5758595a",
            },
            "mapping": {"101": "6500", "257": "0101", "513": "0102", "769": "0103"},
        }
        data = b"ABCD\x65\x00WXYZABCD\x66\x00WXYZ"
        from progress_decompiler.assign_operand_hypothesis import locate_field

        self.assertEqual(2, len(locate_field(data, field)))

    def test_cli_returns_failure_for_unsupported_assign_holdout(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            argv = [
                "progress-decompiler",
                "--validate-assign-operand-holdouts",
                str(root / "holdouts"),
                "--assign-operand-rule",
                str(root / "rule.json"),
                "--assign-operand-rule-sha256",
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
                "run_assign_operand_holdouts",
                return_value={"summary": {"status": "holdout_prediction_inconclusive"}},
            ), patch.object(cli, "write_json_report"), patch.object(sys, "argv", argv):
                self.assertEqual(2, cli.main())
