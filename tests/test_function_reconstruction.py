"""Report and source-reconstruction coverage for function expressions."""
from __future__ import annotations

import os
import re
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from progress_decompiler.inspection_service import InspectionService
from progress_decompiler.models import InspectionRequest
from progress_decompiler.openedge import OpenEdgeConfig
from progress_decompiler.report import build_inspection_report
from progress_decompiler.reconstruction import build_documentary_reconstruction, write_documentary_reconstruction
from progress_decompiler.function_decoder import Refused


REPO_ROOT = Path(__file__).resolve().parents[1]


class FunctionReconstructionTests(unittest.TestCase):
    def test_report_and_documentary_source_for_synthetic_input_without_functions(self):
        # Minimal bounded R-code accepted by the function decoder, with no FUNC signature.
        data = bytearray(128)
        data[0x50:0x54] = (1).to_bytes(4, "little")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "plain.r"
            source.write_bytes(data)

            report = build_inspection_report(source)
            target = root / "plain.p"
            result = write_documentary_reconstruction(target, report)
            raw = target.read_bytes()
            text = raw.decode("cp850")

        self.assertEqual([], report["functions"]["items"])
        self.assertEqual("partial-non-compilable", result.metadata["result_class"])
        self.assertIn("DOCUMENTARY RECONSTRUCTION", text)
        self.assertNotIn("FUNCTIONS RECONSTRUCTED BY", text)
        self.assertEqual(0, result.metadata["functions_decoded"])
        self.assertEqual(raw, text.encode("cp850"))

    def test_functions_are_ordered_and_refusals_documented(self):
        report = {
            "functions": {"rule_id": "function-decoder-v5", "rule_sha256": "abc", "items": [
                {"name": "Second", "status": "decoded", "block_offset": 20, "abl": "FUNCTION Second RETURNS INTEGER (): RETURN 2. END FUNCTION."},
                {"name": "Bad", "status": "refused", "reason": "unsupported"},
                {"name": "First", "status": "decoded", "block_offset": 10, "abl": "FUNCTION First RETURNS INTEGER (): RETURN 1. END FUNCTION."},
            ]},
            "procedures": [{"name": "Sample", "offset": 1}],
            "r_code_metadata": {"text_evidence": [{"value": "/* unsafe */", "raw_hex": "00", "offset": 0}]},
        }
        result = build_documentary_reconstruction(report)
        outside_comments = re.sub(r"/\*.*?\*/", "", result.source, flags=re.DOTALL)
        self.assertLess(outside_comments.index("FUNCTION First"), outside_comments.index("FUNCTION Second"))
        self.assertNotIn("PROCEDURE Sample", outside_comments)
        self.assertNotIn("unsafe", outside_comments)
        self.assertIn("Function Bad refused: unsupported", result.source)
        self.assertEqual(2, result.metadata["functions_decoded"])
        self.assertEqual("partial-non-compilable", result.metadata["result_class"])

    def test_procedures_follow_functions_with_code_base_provenance(self):
        report = {
            "functions": {"rule_id": "function-decoder-v8", "rule_sha256": "f" * 64, "items": [
                {"name": "F", "status": "decoded", "block_offset": 10,
                 "abl": "FUNCTION F RETURNS INTEGER (): RETURN 1. END FUNCTION."},
            ]},
            "procedure_reconstruction": {"rule_id": "function-decoder-v8", "rule_sha256": "f" * 64, "items": [
                {"name": "P", "status": "decoded", "block_offset": 20,
                 "abl": "PROCEDURE P:\n  DEFINE INPUT PARAMETER x AS INTEGER NO-UNDO.\n  RETURN.\nEND PROCEDURE."},
                {"name": "Bad", "status": "refused", "reason": "unsupported shape"},
            ]},
            "procedures": [{"name": "P", "offset": 3}, {"name": "Bad", "offset": 4}],
            "r_code_metadata": {"text_evidence": []},
        }
        result = build_documentary_reconstruction(report)
        self.assertLess(result.source.index("FUNCTION F RETURNS"), result.source.index("PROCEDURE P:"))
        self.assertIn("offset=20 rule=function-decoder-v8 sha256=" + "f" * 64, result.source)
        self.assertIn("Procedure Bad refused: unsupported shape", result.source)
        self.assertEqual(1, result.metadata["procedures_decoded"])
        self.assertIn("Functional reconstruction only for the proven subset", result.metadata["claim"])

    def test_missing_run_dependency_is_recorded_in_documentary_p_metadata(self):
        report = {
            "functions": {"items": []},
            "procedure_reconstruction": {"rule_id": "function-decoder-v10", "rule_sha256": "f" * 64, "items": [
                {"name": "Caller", "status": "decoded", "block_offset": 20,
                 "abl": "PROCEDURE Caller:\n  RUN Missing.\nEND PROCEDURE.",
                 "run_dependencies": ["Missing"], "missing_dependencies": ["Missing"]},
            ]},
            "procedures": [],
            "r_code_metadata": {"text_evidence": []},
        }
        result = build_documentary_reconstruction(report)
        self.assertIn("Procedure Caller has missing RUN dependencies: Missing", result.source)
        self.assertEqual({"Caller": ["Missing"]}, result.metadata["procedure_dependencies_missing"])

    def test_refused_function_decode_is_reported_without_breaking_inspection(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "plain.r"
            source.write_bytes(b"\x00PROC Sample 1,,\x00")
            with patch("progress_decompiler.report.function_decoder.decode_functions", side_effect=Refused("synthetic refusal")):
                report = build_inspection_report(source)
            self.assertEqual("refused", report["functions"]["status"])
            self.assertEqual("synthetic refusal", report["functions"]["reason"])

            corpus = root / "corpus"
            corpus.mkdir()
            with patch("progress_decompiler.report.function_decoder.decode_functions", side_effect=RuntimeError("synthetic decoder failure")):
                result = InspectionService().inspect_one(InspectionRequest(source, corpus, root / "out"))
            self.assertEqual("completed", result.status)
            self.assertEqual("refused", result.report["functions"]["status"])
            self.assertEqual("synthetic decoder failure", result.report["functions"]["reason"])
            raw = result.source_path.read_bytes()
            self.assertEqual(raw, raw.decode("cp850").encode("cp850"))


@unittest.skipUnless(os.environ.get("PROGRESS_R_EVIDENCE_GATE") == "1", "set PROGRESS_R_EVIDENCE_GATE=1 to inspect references/dvbb01.r")
class FunctionReconstructionEvidenceGateTests(unittest.TestCase):
    def test_dvbb01_decoded_colorbgr_is_outside_comment_and_cp850(self):
        path = REPO_ROOT / "referencias" / "dvbb01.r"
        if not path.is_file():
            self.skipTest(f"reference evidence not present: {path}")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            report = build_inspection_report(path)
            decoded = [item for item in report["functions"]["items"] if item.get("status") == "decoded"]
            matches = [item for item in decoded if "ColorBGR" in str(item.get("abl", ""))]
            self.assertTrue(matches, "expected decoded ColorBGR function in dvbb01.r")
            output = root / "dvbb01.p"
            write_documentary_reconstruction(output, report)
            raw = output.read_bytes()
            text = raw.decode("cp850")
            self.assertEqual(raw, text.encode("cp850"))
            outside_comments = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
            self.assertIn("FUNCTION ColorBGR RETURNS INTEGER", outside_comments)
            self.assertEqual(1, report["reconstruction"]["functions_decoded"])


@unittest.skipUnless(os.environ.get("PROGRESS_R_OPENEDGE_DLC"), "set PROGRESS_R_OPENEDGE_DLC to enable isolated OpenEdge compilation")
class FunctionReconstructionOpenEdgeGateTests(unittest.TestCase):
    def test_forward_holdout_reconstruction_compiles(self):
        dlc = Path(os.environ["PROGRESS_R_OPENEDGE_DLC"])
        source = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Documents/progress-r-evidence/holdout-21/artifacts/normal/k_fwd3/1/program.r"
        self.assertTrue(source.is_file(), str(source))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = InspectionService().inspect_one(InspectionRequest(
                source, output_directory=root / "out",
                openedge_config=OpenEdgeConfig(executable=dlc / "bin" / "_progres.exe", dlc=dlc, wrkdir=root),
            ))
            self.assertEqual("completed", result.status)
            compilation = result.report["reconstruction"]["compilation"]
            self.assertEqual("compiled", compilation["status"], compilation)
            self.assertEqual(0, compilation["return_code"])

    def test_dvbb01_reconstruction_compiles_through_inspection_request(self):
        dlc = Path(os.environ["PROGRESS_R_OPENEDGE_DLC"])
        if not dlc.is_dir():
            self.skipTest(f"OpenEdge DLC is not an existing directory: {dlc}")
        executable = dlc / "bin" / "_progres.exe"
        if not executable.is_file():
            self.skipTest(f"OpenEdge compiler not found: {executable}")
        source = REPO_ROOT / "referencias" / "dvbb01.r"
        if not source.is_file():
            self.skipTest(f"reference evidence not present: {source}")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wrkdir = root / "wrkdir"
            wrkdir.mkdir()
            result = InspectionService().inspect_one(InspectionRequest(
                source,
                output_directory=root / "out",
                openedge_config=OpenEdgeConfig(executable=executable, dlc=dlc, wrkdir=wrkdir),
            ))
        self.assertEqual("completed", result.status)
        compilation = result.report["reconstruction"]["compilation"]
        self.assertEqual("compiled", compilation["status"])
        self.assertEqual(0, compilation["return_code"])
        self.assertEqual("partial-non-compilable", result.report["reconstruction"]["result_class"])


if __name__ == "__main__":
    unittest.main()
