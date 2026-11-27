"""Decoder v14: APPLY event TO target (statement record 0x1016) for THIS-PROCEDURE and handle targets.

Layout from controlled OpenEdge 12.2 compiles (stage 37, rodada 0x1016-b, synthetic sources, evidence outside the repo):
- +12 = pool offset of the event expression: CHARACTER string node 0x98 (text from TXS at +16, length +20) or
  inline CHARACTER constant 0x25 with the :U attribute (byte +18 == 0x04, payload at +24), or variable reference 0x22.
- +20/+26: THIS-PROCEDURE = 5 with flag 0x7D; handle reference = pool offset with flag 0x7F.
- +28 == 0 for a single APPLY; refused otherwise (multi-APPLY link field not verified).

Opt-in evidence tests skip when the controlled compiles are absent.
"""
import os
import unittest
from pathlib import Path

from progress_decompiler import function_decoder as fd

EVIDENCE = Path(os.environ.get("USERPROFILE", Path.home())) / "Documents" / "progress-r-evidence" / "stage37-batch-programs"
SYN_A = EVIDENCE / "synth-1016"
SYN_B = EVIDENCE / "synth-1016b"

# (file, procedure) -> rendered APPLY line that the source of the controlled compile implies
EXPECTED_APPLY = {
    ("synth-1016", "s38a_canon.r", "local-exit"): 'APPLY "CLOSE" TO THIS-PROCEDURE.',
    ("synth-1016", "s38b_colon_u.r", "local-exit"): 'APPLY "CLOSE":U TO THIS-PROCEDURE.',
    ("synth-1016", "s38c_choose.r", "local-exit"): 'APPLY "CHOOSE" TO THIS-PROCEDURE.',
    ("synth-1016", "s38e_handle_param.r", "local-exit"): 'APPLY "CLOSE" TO ph.',
    ("synth-1016", "s38g_no_return.r", "local-exit"): 'APPLY "CLOSE" TO THIS-PROCEDURE.',
    ("synth-1016", "s38l_value_changed.r", "local-exit"): 'APPLY "VALUE-CHANGED" TO THIS-PROCEDURE.',
    ("synth-1016", "s38m_close_w_ret_val.r", "local-exit"): 'APPLY "CLOSE" TO THIS-PROCEDURE.',
    ("synth-1016", "s38j_proc_no_handle.r", "local-exit"): 'APPLY "CLOSE" TO THIS-PROCEDURE.',
    ("synth-1016", "s38k_two_procs.r", "local-exit"): 'APPLY "CLOSE" TO THIS-PROCEDURE.',
    ("synth-1016", "s38k_two_procs.r", "pi-outro"): 'APPLY "CHOOSE" TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_e1_close.r", "local-exit"): 'APPLY "CLOSE" TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_e1_choose.r", "local-exit"): 'APPLY "CHOOSE" TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_e1_valchg.r", "local-exit"): 'APPLY "VALUE-CHANGED" TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_e1_xevt.r", "local-exit"): 'APPLY "X-EVT" TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_e3_a_close_b_choose.r", "pi-a"): 'APPLY "CLOSE" TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_e3_a_close_b_choose.r", "pi-b"): 'APPLY "CHOOSE" TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_e3_a_choose_b_close.r", "pi-a"): 'APPLY "CHOOSE" TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_e3_a_choose_b_close.r", "pi-b"): 'APPLY "CLOSE" TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_e4_line30.r", "local-exit"): 'APPLY "CLOSE" TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_f1_initial_same.r", "local-exit"): 'APPLY "CLOSE" TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_f2_other_literal_first.r", "local-exit"): 'APPLY "CLOSE" TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_f4_many_strings.r", "local-exit"): 'APPLY "CLOSE" TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_f5_other_proc_literal.r", "local-exit"): 'APPLY "CLOSE" TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_u1_valchg_colon_u.r", "local-exit"): 'APPLY "VALUE-CHANGED:U" TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_u4_close_colon_u_handle_param.r", "local-exit"): 'APPLY "CLOSE":U TO ph.',
    ("synth-1016b", "s39_u5_lower_plain.r", "local-exit"): 'APPLY "close" TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_u6_close_colon_u_no_return.r", "local-exit"): 'APPLY "CLOSE":U TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_w1_valchg_u.r", "local-exit"): 'APPLY "VALUE-CHANGED":U TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_w2_xevt_u.r", "local-exit"): 'APPLY "X-EVT":U TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_w3_choose_u.r", "local-exit"): 'APPLY "CHOOSE":U TO THIS-PROCEDURE.',
    ("synth-1016b", "s39_w4_close_u_plain_same_proc.r", "local-exit"): 'APPLY "CLOSE":U TO THIS-PROCEDURE.',
}

# (file, procedure) -> refusal reason fragment (named, fail-closed)
EXPECTED_REFUSAL = {
    ("synth-1016", "s38d_handle_local.r", "local-exit"): "reference outside function frame",
    ("synth-1016", "s38f_static_frame.r", "local-exit"): "APPLY target kind not verified",
    ("synth-1016", "s38i_two_applies.r", "local-exit"): "APPLY record fields not verified",
    ("synth-1016b", "s39_e2_cl_ch.r", "local-exit"): "APPLY record fields not verified",
    ("synth-1016b", "s39_e2_ch_cl.r", "local-exit"): "APPLY record fields not verified",
    ("synth-1016b", "s39_e1_var.r", "local-exit"): "ASSIGN target outside function frame",
}


def _decode(folder, name):
    path = folder / name
    if not path.is_file():
        return None
    return {item["name"]: item for item in fd.decode_procedures(path.read_bytes())}


class ApplyIdentityTests(unittest.TestCase):
    def test_rule_is_v14_and_apply_opcode_is_1016(self):
        self.assertEqual("function-decoder-v14", fd.RULE_ID)
        self.assertEqual(0x1016, fd.APPLY_OPCODE)


class ApplyControlledCompileTests(unittest.TestCase):
    def test_expected_events_render_exactly(self):
        checked = 0
        for (folder_name, name, proc), expected in EXPECTED_APPLY.items():
            items = _decode(EVIDENCE / folder_name, name)
            if items is None:
                self.skipTest(f"controlled APPLY evidence absent: {EVIDENCE / folder_name / name}")
            item = items[proc]
            with self.subTest(file=name, procedure=proc):
                self.assertEqual("decoded", item["status"], item.get("reason"))
                lines = [line.strip() for line in item["abl"].splitlines() if line.strip().startswith("APPLY")]
                self.assertEqual([expected], lines)
            checked += 1
        self.assertEqual(len(EXPECTED_APPLY), checked)

    def test_named_refusals_stay_closed(self):
        for (folder_name, name, proc), fragment in EXPECTED_REFUSAL.items():
            items = _decode(EVIDENCE / folder_name, name)
            if items is None:
                self.skipTest(f"controlled APPLY evidence absent: {EVIDENCE / folder_name / name}")
            item = items[proc]
            with self.subTest(file=name, procedure=proc):
                self.assertEqual("refused", item["status"])
                self.assertIn(fragment, item["reason"])


class FrozenTraceabilityTests(unittest.TestCase):
    """Opt-in: the frozen rule file is the product module, with only the RULE_SHA256 line replaced by its own SHA-256."""

    FROZEN = EVIDENCE / "expr-37" / "decode-rule-v14.py"

    def test_product_rule_sha_matches_frozen_file(self):
        if not self.FROZEN.is_file():
            self.skipTest(f"missing frozen rule: {self.FROZEN}")
        import hashlib
        raw = self.FROZEN.read_bytes()
        self.assertEqual(fd.RULE_SHA256, hashlib.sha256(raw).hexdigest().upper())
        self.assertEqual(fd.RULE_ID, "function-decoder-v14")

    def test_frozen_file_differs_from_product_only_in_rule_sha_line(self):
        if not self.FROZEN.is_file():
            self.skipTest(f"missing frozen rule: {self.FROZEN}")
        product = Path(fd.__file__).read_text(encoding="utf-8").splitlines()
        frozen = self.FROZEN.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(product), len(frozen))
        diffs = [(a, b) for a, b in zip(product, frozen) if a != b]
        self.assertEqual(1, len(diffs), diffs)
        self.assertTrue(diffs[0][0].startswith("RULE_SHA256 = "))
        self.assertEqual('RULE_SHA256 = "FROZEN-SELF-REFERENCE"', diffs[0][1])


if __name__ == "__main__":
    unittest.main()
