"""Decoder v13: attribute reference OBJECT:ATTRIBUTE (opcode 0x9D, arity 2) for SESSION and handle-variable objects.

Layout from controlled OpenEdge 12.2 compilation (stage 34 synthetic sources). Unit tests use hand-built R-code;
opt-in tests read controlled evidence (PROGRESS_R_EVIDENCE_GATE=1) and compare with the frozen rule file.
"""
import hashlib
import importlib.util
import os
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from progress_decompiler import function_decoder as fd
from progress_decompiler.function_decoder import ATTR_TABLE, RULE_ID, RULE_SHA256, RCode, Refused, decode_procedures

FROZEN_V13_SHA256 = "0F5C337BA4BE4A63001EC92B650A5DF7587C02F6A7B0EB236C73A8C206E68A29"
FROZEN_V14_SHA256 = "3DA9AF58B96C32417640F4FE5AA7DEEC19ACED0F436C078E309ABD7371CDF695"
EVIDENCE = Path(os.environ.get("USERPROFILE", Path.home())) / "Documents" / "progress-r-evidence"
STAGE34 = EVIDENCE / "stage34-opcode-9d"
SYNTH_S = STAGE34 / "synth" / "s34synth-s.r"
SYNTH_H = STAGE34 / "synth" / "s34synth-h.r"


class FrozenIdentityTests(unittest.TestCase):
    def test_rule_identity_is_v14(self):
        self.assertEqual("function-decoder-v14", RULE_ID)
        self.assertRegex(RULE_SHA256, r"^[0-9A-F]{64}$")
        self.assertEqual(FROZEN_V14_SHA256, RULE_SHA256)


def _attr_rcode(root_rt=1, arity=2, size=32, attr_id=0x47A4, tag=0x08, word=20, flag=0x7D, target_op=0x22):
    """Hand-built 32-byte 0x9D node at pool offset 0x40 (layout: header, child offsets 16/24, A at +16, B at +24)."""
    d = bytearray(0x400)
    o = 0x40

    def put(at, fmt, value):
        width = {"B": 1, "H": 2}[fmt]
        d[at:at + width] = value.to_bytes(width, "little")

    put(o, "B", root_rt); put(o + 1, "B", arity); put(o + 2, "B", fd.ATTR_REF_OPCODE); put(o + 6, "H", size)
    put(o + 8, "H", 16); put(o + 10, "H", 24)
    put(o + 18, "H", attr_id); put(o + 20, "B", tag)
    put(o + 24, "H", word); put(o + 30, "H", flag)
    # handle-variable reference target (type 10, arity 1, opcode 0x22) at pool offset 0x100
    put(0x100, "B", 10); put(0x101, "B", 1); put(0x102, "B", target_op); put(0x106, "H", 24)
    rc = RCode.__new__(RCode)
    rc.d, rc.pool, rc.sB, rc.txs, rc.stmt_base = bytes(d), 0x40 - 0x40, 0x400, -1, 0
    rc.callees, rc._callee_rets = [], {}
    return rc, o


class AttributeReferenceSessionTests(unittest.TestCase):
    def test_session_display_type_renders_as_object_colon_name(self):
        rc, o = _attr_rcode()
        self.assertEqual("SESSION:DISPLAY-TYPE", rc.expr(o, {}))

    def test_session_result_type_must_match_verified_type(self):
        rc, o = _attr_rcode(root_rt=3)
        with self.assertRaisesRegex(Refused, r"attribute DISPLAY-TYPE result type 3 != verified type 1"):
            rc.expr(o, {})

    def test_unverified_session_attribute_refused_by_id(self):
        rc, o = _attr_rcode(attr_id=0x1234)
        with self.assertRaisesRegex(Refused, r"attribute id 0x1234 on SESSION not in verified table"):
            rc.expr(o, {})


def _call_attr(rc, o):
    """Direct call of the attribute branch; only the object sub-expression (handle variable) is stubbed."""
    d = rc.d
    return rc._attr_ref(o, d[o], d[o + 1], int.from_bytes(d[o + 6:o + 8], "little"), {}, 0)


class AttributeReferenceVariableTests(unittest.TestCase):
    def test_handle_variable_object_renders_with_variable_name(self):
        rc, o = _attr_rcode(word=0x100, flag=0x7F, attr_id=0x4202, root_rt=1)
        with patch.object(rc, "expr", return_value="ph"):
            self.assertEqual("ph:SCREEN-VALUE", _call_attr(rc, o))

    def test_handle_valued_attribute_is_refused_by_v11_handle_rule(self):
        rc, o = _attr_rcode(word=0x100, flag=0x7F, attr_id=0x408C, root_rt=10)
        with patch.object(rc, "expr", return_value="ph"), \
             self.assertRaisesRegex(Refused, r"handle-valued attribute FIRST-CHILD not supported \(v11 handle rule\)"):
            _call_attr(rc, o)

    def test_target_must_be_handle_reference(self):
        rc, o = _attr_rcode(word=0x100, flag=0x7F, attr_id=0x4202, root_rt=1, target_op=0x25)
        with self.assertRaisesRegex(Refused, r"attribute object is not a handle reference"):
            _call_attr(rc, o)

    def test_unverified_variable_attribute_refused_by_id(self):
        rc, o = _attr_rcode(word=0x100, flag=0x7F, attr_id=0x800D, root_rt=4)
        with patch.object(rc, "expr", return_value="ph"), \
             self.assertRaisesRegex(Refused, r"attribute id 0x800d on VAR not in verified table"):
            _call_attr(rc, o)

    def test_width_chars_is_not_in_verified_table(self):
        self.assertNotIn(("VAR", 0x800D), ATTR_TABLE)


class AttributeReferenceLayoutTests(unittest.TestCase):
    def test_arity_three_keeps_v12_refusal(self):
        rc, o = _attr_rcode(arity=3, size=56)
        with self.assertRaisesRegex(Refused, rf"opcode 0x9d/3 at {o}$"):
            rc.expr(o, {})

    def test_unverified_tag_refused(self):
        rc, o = _attr_rcode(tag=0x09)
        with self.assertRaisesRegex(Refused, r"attribute reference tag not verified"):
            rc.expr(o, {})

    def test_unverified_object_kind_refused(self):
        rc, o = _attr_rcode(word=20, flag=0x7B)
        with self.assertRaisesRegex(Refused, r"attribute object kind not verified"):
            rc.expr(o, {})

    def test_object_pointer_outside_pool_refused(self):
        rc, o = _attr_rcode(word=0xFFF0, flag=0x7F)
        with self.assertRaisesRegex(Refused, r"attribute object pointer outside pool"):
            rc.expr(o, {})


@unittest.skipUnless(os.environ.get("PROGRESS_R_EVIDENCE_GATE") == "1", "set PROGRESS_R_EVIDENCE_GATE=1 to read controlled evidence")
class SyntheticAttributeEvidenceTests(unittest.TestCase):
    def setUp(self):
        for path in (SYNTH_S, SYNTH_H):
            if not path.is_file():
                self.skipTest(f"missing controlled evidence: {path}")
        self.items = {}
        for path in (SYNTH_S, SYNTH_H):
            for item in decode_procedures(path.read_bytes()):
                self.items[item["name"]] = item

    def test_session_and_handle_attribute_procedures_render(self):
        for name, expected in {
            "s01-dt": "pr = SESSION:DISPLAY-TYPE.",
            "s03-date-format": "pr = SESSION:DATE-FORMAT.",
            "s06-param": "pr = SESSION:PARAMETER.",
            "p01-sv": "pr = ph:SCREEN-VALUE.",
            "p03-label": "pr = ph:LABEL.",
            "p06-sens": "pl = ph:SENSITIVE.",
        }.items():
            with self.subTest(procedure=name):
                self.assertEqual("decoded", self.items[name]["status"])
                self.assertIn(expected, self.items[name]["abl"])

    def test_refusals_are_named_not_generic(self):
        for name in ("p07-width", "p08-fchild", "p10-frame"):
            with self.subTest(procedure=name):
                self.assertEqual("refused", self.items[name]["status"])
                self.assertRegex(self.items[name]["reason"], r"^(attribute id|handle-valued attribute)")

    def test_frozen_rule_agrees_with_product_on_synthetic_evidence(self):
        frozen_path = STAGE34 / "expr-34" / "decode-rule-v13.py"
        if not frozen_path.is_file():
            self.skipTest(f"missing frozen rule: {frozen_path}")
        spec = importlib.util.spec_from_file_location("frozen_function_decode_rule_v13", frozen_path)
        frozen = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(frozen)
        self.assertEqual(FROZEN_V13_SHA256, hashlib.sha256(frozen_path.read_bytes()).hexdigest().upper())
        for path in (SYNTH_S, SYNTH_H):
            data = path.read_bytes()
            for name, entries in frozen.RCode(data).proc_signatures().items():
                with self.subTest(procedure=name):
                    try:
                        expected = ("decoded", frozen.render(frozen.RCode(data).procedure(name, entries[0])))
                    except frozen.Refused as exc:
                        expected = ("refused", str(exc))
                    item = self.items[name]
                    self.assertEqual(expected, (item["status"], item["abl"] if item["status"] == "decoded" else item["reason"]))


if __name__ == "__main__":
    unittest.main()
