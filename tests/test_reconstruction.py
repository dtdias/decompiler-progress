import json
from pathlib import Path
import sys
import tempfile
import unittest
try:
    from reference_corpus import requires_reference
except ImportError:  # imported as tests.<module>
    from tests.reference_corpus import requires_reference
from unittest.mock import patch

from progress_decompiler import cli
from progress_decompiler.config import AppConfig, save_config
from progress_decompiler.report import build_inspection_report
from progress_decompiler.reconstruction import write_documentary_reconstruction
from progress_decompiler.text_candidates import write_text_candidates

try:  # works under both `unittest discover -s tests` and `unittest tests.test_reconstruction`
    from assign_fixture import _fake_ranges, build as build_assign_family
except ImportError:  # pragma: no cover
    from tests.assign_fixture import _fake_ranges, build as build_assign_family

REPO_ROOT = Path(__file__).resolve().parent.parent


class ReconstructionTests(unittest.TestCase):
    def test_decoded_function_forward_prototypes_precede_all_bodies(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "sample.p"
            report = {
                "r_code": "sample.r",
                "r_code_metadata": {"sha256": "abc", "size": 1, "text_evidence": []},
                "procedures": [],
                "functions": {
                    "rule_id": "test", "rule_sha256": "def",
                    "items": [
                        {"status": "decoded", "name": "first", "block_offset": 1,
                         "abl": "FUNCTION first RETURNS INTEGER ():\n  RETURN second().\nEND FUNCTION."},
                        {"status": "decoded", "name": "second", "block_offset": 2,
                         "abl": "FUNCTION second RETURNS INTEGER ():\n  RETURN 2.\nEND FUNCTION."},
                        {"status": "refused", "name": "unknown", "block_offset": 3},
                    ],
                },
            }
            source = write_documentary_reconstruction(output, report).source

        prototype1 = "FUNCTION first RETURNS INTEGER () FORWARD."
        prototype2 = "FUNCTION second RETURNS INTEGER () FORWARD."
        self.assertLess(source.index(prototype1), source.index("FUNCTION first RETURNS INTEGER ():"))
        self.assertLess(source.index(prototype2), source.index("FUNCTION first RETURNS INTEGER ():"))
        self.assertNotIn("FUNCTION unknown", source)

    def test_cli_line_ending_override_and_invalid_value(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "sample.r"
            source.write_bytes(b"\x00PROC Sample 1,,\x00")
            report = root / "report.json"
            output = root / "sample.p"
            args = ["progress-decompiler", "--r-code", str(source), "--output", str(report),
                    "--source-output", str(output), "--line-ending", "lf"]
            with patch.object(sys, "argv", args):
                self.assertEqual(0, cli.main())
            self.assertNotIn(b"\r", output.read_bytes())
            self.assertEqual("lf", json.loads(report.read_text(encoding="utf-8"))["reconstruction"]["line_ending"])
            with patch.object(sys, "argv", args[:-1] + ["invalid"]), self.assertRaises(SystemExit) as error:
                cli.main()
            self.assertEqual(2, error.exception.code)

    def test_cli_writes_documentary_source_in_cp850(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            report_path = root / "report.json"
            source_path = root / "sample.p"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00caf" + bytes([0x82]) + b"\x00")

            with patch.object(
                sys,
                "argv",
                [
                    "progress-decompiler",
                    "--r-code",
                    str(r_code),
                    "--output",
                    str(report_path),
                    "--source-output",
                    str(source_path),
                ],
            ):
                self.assertEqual(0, cli.main())

            source = source_path.read_bytes().decode("cp850")
            companion = (root / "sample.textos.txt").read_bytes()
            report = json.loads(report_path.read_text(encoding="utf-8"))

        self.assertIn("PROCEDURE Sample:", source)
        self.assertIn("TEXT CANDIDATES: 2 extracted to the companion .textos.txt", source)
        self.assertNotIn("caf", source)
        self.assertIn(b"caf" + bytes([0x82]), companion)
        self.assertEqual("sample.textos.txt", report["reconstruction"]["text_candidates_path"])

    def test_cli_suffixes_json_and_source_as_one_output_pair(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            report_path = root / "sample.relatorio.json"
            source_path = root / "sample.p"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00")
            report_path.write_text("existing", encoding="utf-8")

            with patch.object(
                sys,
                "argv",
                [
                    "progress-decompiler",
                    "--r-code",
                    str(r_code),
                    "--output",
                    str(report_path),
                    "--source-output",
                    str(source_path),
                    "--conflict-policy",
                    "suffix",
                ],
            ):
                self.assertEqual(0, cli.main())

            self.assertTrue((root / "sample.2.relatorio.json").is_file())
            self.assertTrue((root / "sample.2.p").is_file())
            self.assertEqual("existing", report_path.read_text(encoding="utf-8"))

    def test_cli_without_openedge_trio_has_no_compilation_key(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            report_path = root / "report.json"
            source_path = root / "sample.p"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00")

            with patch.object(
                sys,
                "argv",
                [
                    "progress-decompiler",
                    "--r-code",
                    str(r_code),
                    "--output",
                    str(report_path),
                    "--source-output",
                    str(source_path),
                ],
            ):
                self.assertEqual(0, cli.main())

            report = json.loads(report_path.read_text(encoding="utf-8"))

        self.assertNotIn("compilation", report["reconstruction"])

    def test_cli_promotes_result_class_with_injected_compiler(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            report_path = root / "report.json"
            source_path = root / "sample.p"
            r_code.write_bytes(build_assign_family("min-size", [(1, 3), (2, 4)]))
            executable = root / "fake_prowin.exe"
            executable.write_bytes(b"not a real compiler")
            dlc = root / "dlc"
            dlc.mkdir()
            wrkdir = root / "wrkdir"
            wrkdir.mkdir()

            def fake_compiler(source, driver, config, workdir):
                return {"status": "compiled", "return_code": 0, "stdout": "ok", "stderr": ""}

            with (
                patch.object(
                    sys,
                    "argv",
                    [
                        "progress-decompiler",
                        "--r-code",
                        str(r_code),
                        "--output",
                        str(report_path),
                        "--source-output",
                        str(source_path),
                        "--openedge-executable",
                        str(executable),
                        "--openedge-dlc",
                        str(dlc),
                        "--openedge-wrkdir",
                        str(wrkdir),
                    ],
                ),
                patch("progress_decompiler.openedge._compile_one", fake_compiler),
                patch("progress_decompiler.assign_decoder.verified_segment_ranges", _fake_ranges),
                patch("progress_decompiler.assign_decoder.parse_segments_from_bytes", lambda data: data),
            ):
                self.assertEqual(0, cli.main())

            report = json.loads(report_path.read_text(encoding="utf-8"))

        self.assertEqual("compilation-validated", report["reconstruction"]["result_class"])
        self.assertEqual("compiled", report["reconstruction"]["compilation"]["status"])

    def test_documentary_source_preserves_text_bytes_and_procedure_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            r_code.write_bytes(b"\x00PROC MinhaRotina 1,,\x00caf" + bytes([0x82]) + b"\x00")
            report = build_inspection_report(r_code)
            output = root / "sample.p"

            reconstruction = write_documentary_reconstruction(output, report)
            source = output.read_bytes().decode("cp850")
            companion = write_text_candidates(root / "sample.textos.txt", report, line_ending="crlf")
            companion_bytes = (root / "sample.textos.txt").read_bytes()
            data = r_code.read_bytes()

        self.assertEqual("partial-non-compilable", reconstruction.metadata["result_class"])
        self.assertIn("PROCEDURE MinhaRotina:", source)
        self.assertNotIn("caf", source)
        self.assertIn(b"caf" + bytes([0x82]), companion_bytes)
        self.assertEqual(2, companion["count"])
        item = next(entry for entry in report["r_code_metadata"]["text_evidence"] if entry["value"] == "café")
        self.assertEqual(data.index(b"caf\x82"), item["offset"])
        self.assertEqual(item["offset"] + 4, item["end_offset"])
        self.assertEqual("63616682", item["raw_hex"])
        self.assertEqual(
            ["ASSIGN-literal family reconstruction refused: " + report["assign_family_decode"]["reason"]],
            reconstruction.metadata["warnings"],
        )

    def test_documentary_source_escapes_unrepresentable_display_and_keeps_raw_hex(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "euro.r"
            r_code.write_bytes(b"Euro \xe2\x82\xac")
            report = build_inspection_report(r_code)
            output = root / "euro.p"

            reconstruction = write_documentary_reconstruction(output, report)
            source = output.read_bytes().decode("cp850")
            companion = write_text_candidates(root / "euro.textos.txt", report, line_ending="crlf")
            companion_text = (root / "euro.textos.txt").read_bytes().decode("cp850")

        self.assertNotIn(r"€", source)
        self.assertIn("raw_hex=4575726f20e282ac", companion_text)
        self.assertEqual(1, companion["escaped_count"])
        self.assertTrue(any("outside CP850" in warning for warning in companion["warnings"]))
        self.assertIn("u20ac", companion_text)
        self.assertTrue(reconstruction.metadata["warnings"])

    def test_documentary_source_defaults_to_crlf_line_endings(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00")
            report = build_inspection_report(r_code)
            output = root / "sample.p"

            write_documentary_reconstruction(output, report)
            raw = output.read_bytes()

        self.assertIn(b"\r\n", raw)
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))

    def test_documentary_source_uses_lf_when_configured(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00")
            report = build_inspection_report(r_code)
            output = root / "sample.p"

            write_documentary_reconstruction(output, report, line_ending="lf")
            raw = output.read_bytes()

        self.assertIn(b"\n", raw)
        self.assertNotIn(b"\r", raw)

    def test_documentary_source_rejects_unknown_line_ending(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00")
            report = build_inspection_report(r_code)
            output = root / "sample.p"

            with self.assertRaises(ValueError):
                write_documentary_reconstruction(output, report, line_ending="cr")

    def test_build_inspection_report_propagates_line_ending_to_reconstruction(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00")

            report = build_inspection_report(r_code, line_ending="lf")

        source = str(report["reconstructed_abl"])
        self.assertIn("\n", source)
        self.assertNotIn("\r", source)

    def test_cli_writes_documentary_source_with_configured_line_ending(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config_path = root / "config.json"
            save_config(AppConfig(output_directory=root, line_ending="lf"), config_path)
            r_code = root / "sample.r"
            report_path = root / "report.json"
            source_path = root / "sample.p"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00")

            with patch.object(
                sys,
                "argv",
                [
                    "progress-decompiler",
                    "--config",
                    str(config_path),
                    "--r-code",
                    str(r_code),
                    "--output",
                    str(report_path),
                    "--source-output",
                    str(source_path),
                ],
            ):
                self.assertEqual(0, cli.main())

            raw = source_path.read_bytes()

        self.assertIn(b"\n", raw)
        self.assertNotIn(b"\r", raw)

    def test_metadata_declares_output_encoding_and_normalized_line_ending(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00")
            report = build_inspection_report(r_code, line_ending="CRLF")

        reconstruction = report["reconstruction"]
        self.assertEqual("cp850", reconstruction["source_encoding"])
        self.assertEqual("cp850", reconstruction["output_encoding"])
        self.assertEqual("crlf", reconstruction["line_ending"])

    def test_report_json_and_sibling_p_agree_on_line_ending_lf(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            source_path = root / "sample.p"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00")

            report = build_inspection_report(r_code, line_ending="lf")
            write_documentary_reconstruction(source_path, report, line_ending="lf")
            raw = source_path.read_bytes()

        self.assertEqual("lf", report["reconstruction"]["line_ending"])
        self.assertNotIn(b"\r", raw)

    def test_report_json_and_sibling_p_agree_on_line_ending_crlf(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            source_path = root / "sample.p"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00")

            report = build_inspection_report(r_code, line_ending="CrLf")
            write_documentary_reconstruction(source_path, report, line_ending="CrLf")
            raw = source_path.read_bytes()

        self.assertEqual("crlf", report["reconstruction"]["line_ending"])
        for index, byte in enumerate(raw):
            if byte == 0x0A:
                self.assertEqual(0x0D, raw[index - 1])

    def test_source_hint_w_referenced_with_provenance_and_p_warning(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            prefix = b"\x00PROC Sample 1,,\x00"
            r_code.write_bytes(prefix + b"run cliente.w\x00")
            report = build_inspection_report(r_code)
            expected_offset = (prefix + b"run ").__len__()

            reconstruction = write_documentary_reconstruction(root / "sample.p", report)
            source = (root / "sample.p").read_bytes().decode("cp850")

        self.assertEqual("w-referenced", report["reconstruction"]["source_hint"])
        evidence = report["reconstruction"]["source_hint_evidence"]
        self.assertEqual(1, len(evidence))
        self.assertEqual("cliente.w", evidence[0]["value"])
        self.assertEqual(expected_offset, evidence[0]["offset"])
        self.assertEqual("inferred", evidence[0]["confidence"])
        self.assertTrue(evidence[0]["rule"])
        self.assertIn("w-referenced", reconstruction.metadata["warnings"][0])
        self.assertIn("not proof of", reconstruction.metadata["warnings"][0])
        self.assertIn("WARNINGS", source)

    def test_source_hint_unknown_without_any_w_reference(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00caf" + bytes([0x82]) + b"\x00")
            report = build_inspection_report(r_code)

            write_documentary_reconstruction(root / "sample.p", report)
            source = (root / "sample.p").read_bytes().decode("cp850")

        self.assertEqual("unknown", report["reconstruction"]["source_hint"])
        self.assertEqual([], report["reconstruction"]["source_hint_evidence"])
        self.assertNotIn("w-referenced", source)

    def test_source_hint_ignores_suggestive_on_disk_filename(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "algo.w.r"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00")
            report = build_inspection_report(r_code)

        self.assertEqual("unknown", report["reconstruction"]["source_hint"])
        self.assertEqual([], report["reconstruction"]["source_hint_evidence"])

    def test_cli_report_declares_configured_line_ending_not_a_literal(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config_path = root / "config.json"
            save_config(AppConfig(output_directory=root, line_ending="lf"), config_path)
            r_code = root / "sample.r"
            report_path = root / "report.json"
            source_path = root / "sample.p"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00")

            with patch.object(
                sys,
                "argv",
                [
                    "progress-decompiler",
                    "--config",
                    str(config_path),
                    "--r-code",
                    str(r_code),
                    "--output",
                    str(report_path),
                    "--source-output",
                    str(source_path),
                ],
            ):
                self.assertEqual(0, cli.main())

            report = json.loads(report_path.read_text(encoding="utf-8"))
            raw = source_path.read_bytes()

        self.assertEqual("lf", report["reconstruction"]["line_ending"])
        self.assertEqual("cp850", report["reconstruction"]["output_encoding"])
        self.assertNotIn(b"\r", raw)

    def test_accepted_assign_family_r_code_writes_family_validated_p_in_the_normal_path(self) -> None:
        """ASSUMPTION: no versioned `.r` fixture of this family exists in the repo or in
        `referencias/`, so this synthetic R-code is built from the frozen rules themselves
        (`tests/assign_fixture.py`, shared with `test_assign_decoder.py`); the fixture-internal
        segment lookup is patched the same way, so `decode_assign_literals` sees a byte layout
        it genuinely recognizes, not a mocked decision."""
        with tempfile.TemporaryDirectory() as temporary_directory, patch(
            "progress_decompiler.assign_decoder.parse_segments_from_bytes", lambda data: data
        ), patch("progress_decompiler.assign_decoder.verified_segment_ranges", _fake_ranges):
            root = Path(temporary_directory)
            r_code = root / "family.r"
            r_code.write_bytes(build_assign_family("min-size", [(1, 7), (2, 2147483647)]))
            output = root / "family.p"

            report = build_inspection_report(r_code)
            reconstruction = write_documentary_reconstruction(output, report)
            source = output.read_bytes().decode("cp850")

        self.assertEqual("family-validated", report["reconstruction"]["result_class"])
        self.assertEqual("family-validated", reconstruction.metadata["result_class"])
        self.assertEqual(2, report["reconstruction"]["statement_count"])
        self.assertEqual("min-size", report["reconstruction"]["profile"])
        self.assertEqual({"status": "accepted"}, report["reconstruction"]["functional_reconstruction"])
        self.assertIn("FAMILY-VALIDATED", source)
        self.assertIn("DEFINE VARIABLE", source)
        self.assertIn("ASSIGN ", source)
        self.assertIn("= 2147483647.", source)
        for assumption in report["assign_family_decode"]["assumptions"]:
            self.assertIn(assumption, source)
        self.assertNotIn("DOCUMENTARY RECONSTRUCTION", source)
        self.assertNotIn("BODY NOT RECOVERED", source)

    def test_refused_assign_family_declares_reason_and_keeps_partial_non_compilable(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00")
            output = root / "sample.p"

            report = build_inspection_report(r_code)
            write_documentary_reconstruction(output, report)
            source = output.read_bytes().decode("cp850")
            reason = report["assign_family_decode"]["reason"]

        self.assertEqual("unknown", report["assign_family_decode"]["status"])
        self.assertEqual("partial-non-compilable", report["reconstruction"]["result_class"])
        self.assertEqual(
            {"status": "refused", "reason": reason},
            report["reconstruction"]["functional_reconstruction"],
        )
        self.assertIn(reason, report["reconstruction"]["warnings"][-1])
        self.assertIn("WARNINGS", source)
        self.assertIn(reason, source)

    @requires_reference("matador.r")
    def test_refused_assign_family_reason_differs_for_a_real_non_family_r_code(self) -> None:
        matador = REPO_ROOT / "referencias" / "matador.r"
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            output = root / "matador.p"

            report = build_inspection_report(matador)
            write_documentary_reconstruction(output, report)
            source = output.read_bytes().decode("cp850")

        self.assertEqual("unknown", report["assign_family_decode"]["status"])
        self.assertEqual("partial-non-compilable", report["reconstruction"]["result_class"])
        self.assertEqual("refused", report["reconstruction"]["functional_reconstruction"]["status"])
        self.assertIn(report["assign_family_decode"]["reason"], source)
        small_sample_reason = "segments not admitted"
        self.assertNotEqual(small_sample_reason, report["assign_family_decode"]["reason"])

    def test_refusal_reason_never_becomes_family_validated_text(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00")
            output = root / "sample.p"

            report = build_inspection_report(r_code)
            write_documentary_reconstruction(output, report)
            source = output.read_bytes().decode("cp850")

        self.assertNotIn("FAMILY-VALIDATED", source)
        self.assertNotIn("FAMILY-VALIDATED", json.dumps(report["reconstruction"]))
