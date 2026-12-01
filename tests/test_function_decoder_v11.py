"""Decoder v11: HANDLE (code 10, equivalent to WIDGET-HANDLE) and COM-HANDLE (code 14) boundaries."""
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from progress_decompiler.function_decoder import (
    HANDLE_CODE_EQUIVALENCE, RCode, Refused, TYPES, _type_provenance, decode_procedures, tname,
)


def _bare_rcode(data: bytes = b"") -> RCode:
    rc = RCode.__new__(RCode)
    rc.d = data
    rc.callees = []
    return rc


class HandleTypeUnitTests(unittest.TestCase):
    def test_codes_render_to_abl_keywords(self):
        self.assertEqual("HANDLE", tname(10))
        self.assertEqual("COM-HANDLE", tname(14))
        self.assertEqual({10: ("HANDLE", ("WIDGET-HANDLE",))}, HANDLE_CODE_EQUIVALENCE)

    def test_unlisted_codes_still_refused_with_code_named(self):
        for code in (6, 7, 8, 11, 13, 34, 39, 40, 41):
            with self.subTest(code=code), self.assertRaisesRegex(Refused, rf"unsupported data type {code}\b"):
                tname(code)
        self.assertNotIn(7, TYPES)

    def test_handle_types_accept_equality_only(self):
        self.assertTrue(RCode._type_compatible(10, 10))
        self.assertTrue(RCode._type_compatible(14, 14))
        self.assertFalse(RCode._type_compatible(10, 14))
        self.assertFalse(RCode._type_compatible(10, 1))
        self.assertFalse(RCode._type_compatible(14, 10))

    def test_provenance_marks_code_10_as_equivalent_and_14_as_unique(self):
        proc = {"params": [{"type": 10}, {"type": 1}], "locals": {(2, 3): 14}}
        provenance = _type_provenance(proc)
        self.assertEqual([10, 14], [item["code"] for item in provenance])
        self.assertEqual("equivalent", provenance[0]["status"])
        self.assertEqual(["WIDGET-HANDLE"], provenance[0]["alternatives"])
        self.assertIn("indistinguishable", provenance[0]["note"])
        self.assertEqual("unique-controlled", provenance[1]["status"])
        self.assertEqual([], _type_provenance({"params": [{"type": 1}], "locals": {}}))


class UpfrontParameterTypeTests(unittest.TestCase):
    def test_unknown_parameter_type_is_named_with_index_before_base_scan(self):
        rc = _bare_rcode()
        sig = {"params": [{"mode": 1, "name": "a", "type": 10, "extent": 0},
                          {"mode": 1, "name": "b", "type": 8, "extent": 0}]}
        with patch.object(rc, "proc_record", return_value=(0, (0, 0))), \
             patch.object(rc, "proc_base", side_effect=AssertionError("base scan must not run")):
            with self.assertRaisesRegex(Refused, r"^procedure X: unsupported data type 8 in parameter 2$"):
                rc.procedure("X", sig)

    def test_handle_parameters_pass_upfront_check_and_reach_base_scan(self):
        rc = _bare_rcode()
        sig = {"params": [{"mode": 1, "name": "a", "type": 10, "extent": 0},
                          {"mode": 1, "name": "b", "type": 14, "extent": 0}]}
        with patch.object(rc, "proc_record", return_value=(0, (0, 0))), \
             patch.object(rc, "proc_base", side_effect=Refused("base scan reached")) as scan:
            with self.assertRaisesRegex(Refused, r"^base scan reached$"):
                rc.procedure("X", sig)
            scan.assert_called_once()


# Depends on LOCAL evidence (not in the repo): %USERPROFILE%\Documents\progress-r-evidence\stage29-code-base\handle-controlled\hctrl.r,
# produced by an isolated OpenEdge 12.2 compilation of synthetic source. Opt-in only; skipped in the default suite.
@unittest.skipUnless(os.environ.get("PROGRESS_R_EVIDENCE_GATE") == "1", "set PROGRESS_R_EVIDENCE_GATE=1 to read controlled evidence")
class HandleControlledEvidenceTests(unittest.TestCase):
    """Controlled OpenEdge 12.2 compilation (stage 29, synthetic source), decoded by the product."""
    PATH = Path(os.environ.get("USERPROFILE", Path.home())) / "Documents" / "progress-r-evidence" / "stage29-code-base" / "handle-controlled" / "hctrl.r"

    def setUp(self):
        if not self.PATH.is_file():
            self.skipTest(f"missing controlled evidence: {self.PATH}")
        self.items = {item["name"]: item for item in decode_procedures(self.PATH.read_bytes())}

    def test_handle_parameter_renders_as_handle_with_equivalence_note(self):
        item = self.items["hp_param_nu"]
        self.assertEqual("decoded", item["status"])
        self.assertIn("DEFINE INPUT PARAMETER p AS HANDLE NO-UNDO.", item["abl"])
        self.assertEqual("equivalent", item["type_provenance"][0]["status"])

    def test_widget_handle_source_is_not_distinguishable(self):
        self.assertEqual(self.items["hp_param_nu"]["abl"].replace("hp_param_nu", "X"),
                         self.items["hp_widget_nu"]["abl"].replace("hp_widget_nu", "X"))

    def test_com_handle_renders_unique(self):
        item = self.items["ch_param_nu"]
        self.assertIn("AS COM-HANDLE NO-UNDO", item["abl"])
        self.assertEqual("unique-controlled", item["type_provenance"][0]["status"])

    def test_explicit_initial_unknown_equals_absent_initial(self):
        def body(name):
            return self.items[name]["abl"].replace(name, "X")
        self.assertEqual(body("ref_nu"), body("ref_nu_init"))
        self.assertEqual(body("ref_u"), body("ref_u_init"))
        self.assertNotIn("INITIAL", self.items["ref_nu_init"]["abl"])

    def test_handle_assignment_decoded_and_attribute_or_operand_use_refused(self):
        self.assertIn("lv3 = p.", self.items["assign_hp"]["abl"])
        # v13 supersedes the v11 refusal for compile-verified attribute references (NAME on a handle variable).
        self.assertEqual("decoded", self.items["ref_attr"]["status"])
        self.assertIn("lv3 = p:NAME.", self.items["ref_attr"]["abl"])
        self.assertEqual("refused", self.items["ref_valid"]["status"])
        self.assertEqual("refused", self.items["ref_cmp_eq"]["status"])
        self.assertIn("handle operand", self.items["ref_cmp_eq"]["reason"])


def _report(items):
    return {
        "r_code": "synthetic.r",
        "r_code_metadata": {"sha256": "0" * 64, "size": 1, "text_evidence": []},
        "procedures": [],
        "functions": {"items": []},
        "procedure_reconstruction": {"rule_id": "function-decoder-v11", "rule_sha256": "42F6CA1E8D875E3909C399DD999F7A70747B2B51EA193A48749A5C59A986CEB2", "items": items},
    }


HANDLE_ITEM = {
    "name": "p_handle", "status": "decoded", "block_offset": 100,
    "abl": "PROCEDURE p_handle:\n  DEFINE INPUT PARAMETER p AS HANDLE NO-UNDO.\n  RETURN.\nEND PROCEDURE.",
    "type_provenance": [{"code": 10, "rendered": "HANDLE", "alternatives": ["WIDGET-HANDLE"], "status": "equivalent",
                         "note": "x"}],
}
PLAIN_ITEM = {
    "name": "p_plain", "status": "decoded", "block_offset": 200,
    "abl": "PROCEDURE p_plain:\n  RETURN.\nEND PROCEDURE.",
}


class ReconstructionProvenanceTests(unittest.TestCase):
    """Product path: build_documentary_reconstruction (the .p writer and report metadata)."""

    def test_p_shows_equivalence_without_validation_notice_and_report_keeps_behaviour_evidence(self):
        from progress_decompiler.reconstruction import build_documentary_reconstruction
        result = build_documentary_reconstruction(_report([HANDLE_ITEM, PLAIN_ITEM]))
        source = result.source
        self.assertIn("/* TYPE provenance: HANDLE equivalente a WIDGET-HANDLE (indistinguiveis no R-code); "
                      "palavra-chave original nao recuperavel. */", source)
        self.assertNotIn("BEHAVIOUR", source)
        self.assertNotIn("validacao apenas de compilacao", source)
        self.assertNotIn("unvalidated", source)
        self.assertIn("Result: PARTIAL NON-COMPILABLE", source)
        self.assertIn("partial ABL; other content is documentary.", source)
        source.encode("cp850")
        self.assertTrue(source.isascii(), "provenance comments must stay ASCII")
        entries = result.metadata["procedure_type_provenance"]
        self.assertEqual(["p_handle"], [entry["name"] for entry in entries])
        self.assertEqual("none-for-rule", entries[0]["behaviour_evidence"])
        self.assertEqual("equivalent", entries[0]["type_provenance"][0]["status"])
        self.assertEqual(result.metadata["result_class"], "partial-non-compilable")

    def test_plain_procedure_has_no_provenance_comment_or_report_field(self):
        from progress_decompiler.reconstruction import build_documentary_reconstruction
        result = build_documentary_reconstruction(_report([PLAIN_ITEM]))
        self.assertNotIn("TYPE provenance", result.source)
        self.assertNotIn("BEHAVIOUR:", result.source)
        self.assertEqual([], result.metadata["procedure_type_provenance"])


@unittest.skipUnless(os.environ.get("PROGRESS_R_EVIDENCE_GATE") == "1", "set PROGRESS_R_EVIDENCE_GATE=1 to read controlled evidence")
class HandleReconstructionEvidenceTests(unittest.TestCase):
    """Product path on the controlled .r: decode_procedures -> build_documentary_reconstruction."""

    def test_controlled_handle_items_flow_into_p_and_report(self):
        from progress_decompiler.reconstruction import build_documentary_reconstruction
        path = HandleControlledEvidenceTests.PATH
        if not path.is_file():
            self.skipTest(f"missing controlled evidence: {path}")
        items = decode_procedures(path.read_bytes())
        report = _report([item for item in items if item["status"] == "decoded"])
        result = build_documentary_reconstruction(report)
        self.assertIn("TYPE provenance: HANDLE equivalente a WIDGET-HANDLE", result.source)
        self.assertNotIn("BEHAVIOUR", result.source)
        names = {entry["name"] for entry in result.metadata["procedure_type_provenance"]}
        self.assertIn("hp_param_nu", names)
        self.assertNotIn("loc_nu", names)
        hp_entry = next(entry for entry in result.metadata["procedure_type_provenance"] if entry["name"] == "hp_param_nu")
        self.assertEqual("none-for-rule", hp_entry["behaviour_evidence"])


if __name__ == "__main__":
    unittest.main()
