from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import json
import tempfile
import unittest

from progress_decompiler.inspection_service import InspectionService
from progress_decompiler.models import InspectionRequest
from progress_decompiler.r_code import extract_text_evidence
from progress_decompiler.reconstruction import build_documentary_reconstruction, write_documentary_reconstruction
from progress_decompiler.text_candidates import (
    TEXT_FILE_SUFFIX,
    build_text_candidates_document,
    classify,
    record_text_candidates,
    write_text_candidates,
)

PROVENANCE_KEYS = {"value", "offset", "end_offset", "encoding", "raw_hex", "confidence"}


def _item(value: str, offset: int, encoding: str = "cp850") -> dict[str, object]:
    raw = value.encode("cp850", errors="replace")
    return {
        "value": value,
        "offset": offset,
        "end_offset": offset + len(raw),
        "encoding": encoding,
        "raw_hex": raw.hex(),
        "confidence": "observed",
    }


def _report(evidence: list[dict[str, object]]) -> dict[str, object]:
    return {
        "r_code": "C:\\fonte\\sample.r",
        "r_code_metadata": {"sha256": "ab" * 32, "size": 64, "text_evidence": evidence},
        "procedures": [{"name": "pi-x", "offset": 40, "rule": "nul_proc_marker_v1", "confidence": "structural"}],
        "functions": {"items": []},
        "procedure_reconstruction": {"items": []},
        "assign_family_decode": {"status": "unknown", "reason": "not a family"},
    }


class TextCandidatesTests(unittest.TestCase):
    def test_heuristic_groups_follow_fixed_rules(self) -> None:
        self.assertEqual("path", classify("C:\\jenkins\\cp0416rp.p"))
        self.assertEqual("path", classify("cp0416rp.p"))
        self.assertEqual("short", classify("x(60)"))
        self.assertEqual("spaced", classify("Nome do cliente"))
        self.assertEqual("names", classify("CD-FUNCAODESCRICAOATIVO"))
        self.assertEqual("other", classify("±³I\\Äj"))

    def test_companion_file_is_cp850_with_header_groups_and_escapes(self) -> None:
        evidence = [
            _item("Nome do cliente", 100),
            _item("CD-FUNCAODESCRICAOATIVO", 200),
            _item("C:\\dir\\a.w", 300),
            _item("x(60)", 400),
            _item("\u01c5 lh", 500, encoding="utf-8"),
        ]
        text, summary = build_text_candidates_document(_report(evidence), line_ending="lf")
        raw = text.encode("cp850", errors="strict")

        self.assertEqual(5, summary["count"])
        self.assertEqual({"spaced": 1, "names": 1, "path": 1, "short": 2, "other": 0}, summary["groups"])
        self.assertEqual(1, summary["escaped_count"])
        self.assertIn("NAO sao codigo ABL", text)
        self.assertIn("HEURISTICA", text)
        self.assertIn("== Textos com espaços (rótulos, mensagens) (1)", text)
        self.assertIn("100  Nome do cliente", text)
        self.assertIn("== Fragmentos curtos (até 5 caracteres) (2)", text)
        self.assertIn("500  \\u01c5 lh  [raw_hex=", text)
        self.assertEqual(text, raw.decode("cp850"))
        self.assertTrue(any("outside CP850" in warning for warning in summary["warnings"]))

    def test_p_keeps_pointer_not_candidate_list(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "sample.p"
            report = _report([_item("Nome do cliente", 100), _item("Item", 200)])
            write_documentary_reconstruction(output, report)
            source = output.read_bytes().decode("cp850")

        self.assertNotIn("OBSERVED TEXT CANDIDATES", source)
        self.assertNotIn("Nome do cliente", source)
        self.assertNotIn("// ", source)
        self.assertIn(f"TEXT CANDIDATES: 2 extracted to the companion {TEXT_FILE_SUFFIX} file", source)
        self.assertIn("Result: PARTIAL NON-COMPILABLE", source)

    def test_json_keeps_every_candidate_with_full_provenance(self) -> None:
        data = b"\x00PROC Sample 1,,\x00" + b"Nome do cliente\x00" + b"ABCDEFGH\x00" + "café-ok".encode("utf-16-le") + b"\x00"
        expected, truncated = extract_text_evidence(data)
        self.assertFalse(truncated)
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            r_code.write_bytes(data)
            result = InspectionService().inspect_one(
                InspectionRequest(
                    input_path=r_code,
                    output_directory=root / "out",
                    write_report=True,
                    write_source=True,
                    conflict_policy="fail",
                )
            )
            report = json.loads(result.report_path.read_text(encoding="utf-8"))

        self.assertEqual("completed", result.status)
        recorded = report["r_code_metadata"]["text_evidence"]
        self.assertEqual([asdict(item) for item in expected], recorded)
        for item in recorded:
            self.assertEqual(PROVENANCE_KEYS, set(item.keys()))
            self.assertEqual(data[item["offset"]:item["end_offset"]], bytes.fromhex(item["raw_hex"]))
        self.assertEqual(len(expected), report["reconstruction"]["text_evidence_count"])
        self.assertEqual(len(expected), report["reconstruction"]["text_candidates_count"])
        self.assertEqual(result.text_path.name, report["reconstruction"]["text_candidates_path"])

    def test_text_file_and_report_pointer_share_one_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            report = _report([_item("Nome do cliente", 100)])
            report["reconstruction"] = build_documentary_reconstruction(report).metadata
            record = write_text_candidates(root / "sample.textos.txt", report, line_ending="crlf")
            updated = record_text_candidates(report, record)
            raw = (root / "sample.textos.txt").read_bytes()

        self.assertEqual(sha256(raw).hexdigest(), updated["reconstruction"]["text_candidates_sha256"])
        self.assertIn(b"\r\n", raw)
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))

    def test_existing_text_file_is_never_overwritten_under_fail_policy(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00Nome do cliente\x00")
            existing = root / "out" / f"sample{TEXT_FILE_SUFFIX}"
            existing.parent.mkdir()
            existing.write_bytes(b"do not touch")
            result = InspectionService().inspect_one(
                InspectionRequest(
                    input_path=r_code,
                    output_directory=root / "out",
                    write_report=True,
                    write_source=True,
                    conflict_policy="fail",
                )
            )
            kept = existing.read_bytes()

        self.assertEqual("failed", result.status)
        self.assertIn("text already exists", result.error or "")
        self.assertEqual(b"do not touch", kept)

    def test_suffix_policy_moves_text_file_with_source_and_report(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00Nome do cliente\x00")
            output = root / "out"
            first = InspectionService().inspect_one(
                InspectionRequest(input_path=r_code, output_directory=output, write_report=True, write_source=True, conflict_policy="suffix")
            )
            second = InspectionService().inspect_one(
                InspectionRequest(input_path=r_code, output_directory=output, write_report=True, write_source=True, conflict_policy="suffix")
            )

        self.assertEqual("sample.textos.txt", first.text_path.name)
        self.assertEqual("sample.textos.2.txt", second.text_path.name)
        self.assertEqual("sample.2.p", second.source_path.name)
        self.assertEqual("sample.2.relatorio.json", second.report_path.name)


if __name__ == "__main__":
    unittest.main()
