"""Decoder v12: ENTRY with 3 arguments (opcode 0x54/3) and CASE without WHEN entries (empty or OTHERWISE-only)."""
import hashlib
import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from progress_decompiler.function_decoder import RULE_ID, RULE_SHA256, RCode, Refused, decode_procedures

FROZEN_V12_SHA256 = "E0B0C3419300B566EEB4CDE3F138FABF58BD3CFB3ED70F83B874C16742DC23ED"
EVIDENCE = Path(os.environ.get("USERPROFILE", Path.home())) / "Documents" / "progress-r-evidence"


class FrozenIdentityTests(unittest.TestCase):
    def test_rule_identity_is_frozen_v12(self):
        self.assertEqual("function-decoder-v12", RULE_ID)
        self.assertEqual(FROZEN_V12_SHA256, RULE_SHA256)


def _entry3_rcode(delimiter_type=1):
    """Hand-built ENTRY(2, "a;b", ";") node (layout from controlled OpenEdge 12.2 R-code, stage 32)."""
    data = bytearray(0x300)
    o, c0, c1, c2, txs = 0x40, 0x40 + 0x10, 0x40 + 0x30, 0x40 + 0x48, 0x200

    def put(at, fmt, value):
        data[at:at + len(fmt)] = value.to_bytes(len(fmt), "little")

    put(o, "b", 1); put(o + 1, "b", 3); put(o + 2, "b", 0x54); put(o + 6, "H", 0x70)
    put(o + 8, "H", 0x10); put(o + 10, "H", 0x30); put(o + 12, "H", 0x48)
    # child 0: integer constant 2 (size 0x20, dtype 4 at +19, i64 at +24)
    put(c0, "b", 4); put(c0 + 1, "b", 1); put(c0 + 2, "b", 0x25); put(c0 + 6, "H", 0x20)
    put(c0 + 19, "b", 4); put(c0 + 24, "q", 2)
    # child 1: string "a;b" (size 0x18, text offset +16, length +20 relative to TXS)
    put(c1, "b", 1); put(c1 + 1, "b", 1); put(c1 + 2, "b", 0x98); put(c1 + 6, "H", 0x18)
    put(c1 + 16, "I", 8); put(c1 + 20, "I", 3)
    data[txs + 8:txs + 11] = b"a;b"
    # child 2: delimiter (string ";" or, for refusal tests, an integer constant)
    if delimiter_type == 1:
        put(c2, "b", 1); put(c2 + 1, "b", 1); put(c2 + 2, "b", 0x98); put(c2 + 6, "H", 0x18)
        put(c2 + 16, "I", 12); put(c2 + 20, "I", 1)
        data[txs + 12:txs + 13] = b";"
    else:
        put(c2, "b", 4); put(c2 + 1, "b", 1); put(c2 + 2, "b", 0x25); put(c2 + 6, "H", 0x20)
        put(c2 + 19, "b", 4); put(c2 + 24, "q", 1)
    rc = RCode.__new__(RCode)
    rc.d, rc.pool, rc.sB, rc.txs = bytes(data), 0x40, 0x2C0, txs
    return rc, o


class EntryArityThreeTests(unittest.TestCase):
    def test_entry_with_explicit_delimiter_renders_in_source_order(self):
        rc, o = _entry3_rcode()
        self.assertEqual('ENTRY(2, "a;b", ";")', rc.expr(o, {}))

    def test_entry_delimiter_must_be_character(self):
        rc, o = _entry3_rcode(delimiter_type=4)
        with self.assertRaisesRegex(Refused, r"ENTRY delimiter type 4 != CHARACTER"):
            rc.expr(o, {})

    def test_other_nary2_opcodes_keep_arity_two_only(self):
        rc, o = _entry3_rcode()
        rc.d = bytearray(rc.d); rc.d[o + 2] = 0x53  # LOOKUP with arity 3 must stay refused
        with self.assertRaisesRegex(Refused, r"opcode 0x53/3"):
            rc.expr(o, {})

    def test_entry_arity_four_is_refused(self):
        rc, o = _entry3_rcode()
        rc.d = bytearray(rc.d); rc.d[o + 1] = 4
        with self.assertRaisesRegex(Refused, r"opcode 0x54/4"):
            rc.expr(o, {})


def _case_rcode(values, stmt_base=0):
    rc = RCode.__new__(RCode)
    rc.d, rc.stmt_base, rc._fname, rc._names, rc.txs, rc.pool = b"", stmt_base, "F", {}, -1, 0
    rc.u32 = lambda pos: values.get(pos, 0)
    return rc


POS, LINE = 0x100, 5


def _record(first=0, oth=0, exit_word=0):
    return {POS + 16: first, POS + 20: oth, POS + 24: LINE + 1, POS + 28: 0, POS + 32: 0, POS + 0x24: exit_word}


class CaseWithoutWhenTests(unittest.TestCase):
    def test_empty_case_has_no_branches_and_ends_after_record(self):
        rc = _case_rcode(_record())
        with patch.object(rc, "expr", return_value="pn"):
            self.assertEqual((("CASE", LINE, "pn", [], None), POS + 0x28), rc._case(POS, LINE, 0))

    def test_otherwise_only_case_starts_branch_at_record_end(self):
        after = POS + 0x28
        rc = _case_rcode(_record(oth=after))
        with patch.object(rc, "expr", return_value="pn"), \
             patch.object(rc, "_branch", return_value=(("RETURN", 6, "0"), 0x150)) as branch:
            result = rc._case(POS, LINE, 0)
        self.assertEqual((("CASE", LINE, "pn", [], ("RETURN", 6, "0")), 0x150), result)
        branch.assert_called_once_with(after, after, None, 0)

    def test_nonzero_exit_pointer_without_when_is_refused_not_guessed(self):
        rc = _case_rcode(_record(exit_word=0x1B0))
        with patch.object(rc, "expr", return_value="pn"), \
             self.assertRaisesRegex(Refused, r"exit pointer 0x1b0 not derived"):
            rc._case(POS, LINE, 0)

    def test_when_chain_still_requires_first_entry_at_record_end(self):
        rc = _case_rcode({POS + 16: 0x80, POS + 20: 0, POS + 24: LINE + 1, POS + 28: 0, POS + 32: 0})
        with patch.object(rc, "expr", return_value="pn"), \
             self.assertRaisesRegex(Refused, r"CASE first WHEN"):
            rc._case(POS, LINE, 0)


# Depends on LOCAL evidence (not in the repo): %USERPROFILE%\Documents\progress-r-evidence\stage32-entry-case\synth\s32synth.r,
# an isolated OpenEdge 12.2 compilation of synthetic ENTRY/CASE source. Opt-in only; skipped in the default suite.
SYNTH_R = EVIDENCE / "stage32-entry-case" / "synth" / "s32synth.r"


@unittest.skipUnless(os.environ.get("PROGRESS_R_EVIDENCE_GATE") == "1", "set PROGRESS_R_EVIDENCE_GATE=1 to read controlled evidence")
class SyntheticEntryCaseEvidenceTests(unittest.TestCase):
    def setUp(self):
        if not SYNTH_R.is_file():
            self.skipTest(f"missing controlled evidence: {SYNTH_R}")
        self.items = {item["name"]: item for item in decode_procedures(SYNTH_R.read_bytes())}

    def test_every_synthetic_procedure_decodes_except_explicit_refusal(self):
        # c15 (empty CASE followed by a statement) has a non-zero exit pointer at record+0x24: refused, not guessed.
        refused = {name: item["reason"] for name, item in self.items.items() if item["status"] != "decoded"}
        self.assertEqual({"c15": "c15: CASE without WHEN: exit pointer 0x1b0 not derived at 25771"}, refused)

    def test_entry_arity_two_and_three_render_as_source(self):
        self.assertIn('pr = ENTRY(2, pa).', self.items["e2a"]["abl"])
        self.assertIn('pr = ENTRY(2, pa, ";").', self.items["e3a"]["abl"])
        self.assertIn('pr = ENTRY(2, pa, pd).', self.items["e3b"]["abl"])
        self.assertIn('pr = ENTRY(pn, pa, ";").', self.items["e3c"]["abl"])
        self.assertIn('pr = ENTRY(1, "a;b", ";").', self.items["e3d"]["abl"])
        self.assertIn('ENTRY(2, pa, CHR(9))', self.items["e3f"]["abl"])

    def test_case_variants_render_with_branches(self):
        self.assertIn("WHEN 1 THEN", self.items["c1"]["abl"])
        self.assertIn("OTHERWISE", self.items["c1"]["abl"])
        self.assertIn("WHEN 1 OR WHEN 2 THEN", self.items["c3"]["abl"])
        self.assertIn('WHEN "y" OR WHEN "z" THEN', self.items["c4"]["abl"])
        self.assertIn("WHEN 1 THEN\n      DO:", self.items["c5"]["abl"])
        self.assertIn("CASE pm:", self.items["c6"]["abl"])
        self.assertNotIn("WHEN", self.items["c8"]["abl"])
        self.assertIn("OTHERWISE", self.items["c8"]["abl"])
        self.assertRegex(self.items["c16"]["abl"], r"CASE pn:\n\s+END CASE\.")
        self.assertRegex(self.items["c12"]["abl"], r"CASE pa:\n\s+OTHERWISE")
        self.assertIn("ENTRY(2, pa, CHR(9))", self.items["e3f"]["abl"])

    def test_frozen_rule_agrees_with_product_on_synthetic_evidence(self):
        frozen_path = EVIDENCE / "expr-32" / "decode-rule-v12.py"
        spec = importlib.util.spec_from_file_location("frozen_function_decode_rule_v12", frozen_path)
        frozen = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(frozen)
        self.assertEqual(FROZEN_V12_SHA256, hashlib.sha256(frozen_path.read_bytes()).hexdigest().upper())
        data = SYNTH_R.read_bytes()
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
