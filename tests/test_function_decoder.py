"""Opt-in regression tests for the externally frozen function-expression rule."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import unittest

from progress_decompiler.function_decoder import RCode, Refused, decode_functions


def _evidence_root() -> Path:
    return Path(os.environ.get("USERPROFILE", Path.home())) / "Documents" / "progress-r-evidence"


def _load_rule():
    path = _evidence_root() / "expr-15" / "decode-rule-v2.py"
    spec = importlib.util.spec_from_file_location("frozen_function_decode_rule_v2", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load frozen rule: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FunctionDecoderUnitTests(unittest.TestCase):
    @staticmethod
    def _valid_rcode(data=None):
        data = bytearray(128) if data is None else bytearray(data)
        data[0x50:0x54] = (1).to_bytes(4, "little")
        return RCode(bytes(data))

    def test_very_short_inputs_are_refused(self):
        for data in (b"", b"x", bytes(16), bytes(80)):
            with self.subTest(length=len(data)):
                with self.assertRaises(Refused):
                    RCode(data)

    def test_checked_integer_helpers_reject_invalid_offsets(self):
        rcode = self._valid_rcode()
        for helper, width in ((rcode.u8, 1), (rcode.u16, 2), (rcode.u32, 4), (rcode.i64, 8)):
            for offset in (-1, len(rcode.d) - width + 1):
                with self.subTest(helper=helper.__name__, offset=offset):
                    with self.assertRaises(Refused):
                        helper(offset)

    def test_checked_integer_helpers_read_valid_values(self):
        data = bytearray(128)
        data[0:8] = (0x8877665544332211).to_bytes(8, "little", signed=False)
        rcode = self._valid_rcode(data)
        self.assertEqual(0x11, rcode.u8(0))
        self.assertEqual(0x2211, rcode.u16(0))
        self.assertEqual(0x44332211, rcode.u32(0))
        self.assertEqual(-0x778899AABBCCDDEF, rcode.i64(0))

    def test_short_invalid_bytes_are_refused(self):
        with self.assertRaises(Refused):
            RCode(b"\0" * 80)

    def test_descriptor_table_outside_input_is_refused(self):
        data = bytearray(128)
        data[0x38:0x3c] = (0xffffffff).to_bytes(4, "little")
        with self.assertRaisesRegex(Refused, "descriptor table out of bounds"):
            RCode(bytes(data))

    def test_invalid_tail_is_refused(self):
        data = bytearray(128)
        data[0x50:0x54] = (0).to_bytes(4, "little")
        with self.assertRaisesRegex(Refused, "tail out of bounds"):
            RCode(bytes(data))

    def test_decode_functions_without_func_signatures_is_empty(self):
        data = bytearray(128)
        data[0x50:0x54] = (1).to_bytes(4, "little")
        self.assertEqual([], decode_functions(bytes(data)))


@unittest.skipUnless(os.environ.get("PROGRESS_R_EVIDENCE_GATE") == "1", "set PROGRESS_R_EVIDENCE_GATE=1 to read external evidence")
class FunctionEvidenceGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rule = _load_rule()

    def _compare_file(self, path: Path):
        data = path.read_bytes()
        rcode = self.rule.RCode(data)
        signatures = rcode.signatures()
        actual = decode_functions(data)
        self.assertEqual(list(signatures), [item["name"] for item in actual])
        for (name, sigs), item in zip(signatures.items(), actual):
            if len(sigs) != 1:
                with self.subTest(file=str(path), function=name):
                    self.assertEqual(("refused", "duplicate signatures"), (item["status"], item["reason"]))
                continue
            try:
                function = rcode.function(name, sigs[0])
                result = ("decoded", self.rule.render(function))
            except self.rule.Refused as exc:
                result = ("refused", str(exc))
            with self.subTest(file=str(path), function=name):
                self.assertEqual(result, (item["status"], item["abl"] if item["status"] == "decoded" else item["reason"]))

    def test_holdout_runs_and_named_reference_corpus(self):
        root = _evidence_root()
        holdout = root / "holdout-17" / "artifacts" / "normal"
        holdout_files = sorted(holdout.glob("*/1/program.r"))
        self.assertTrue(holdout_files, f"no holdout-17 run-1 R-code files under {holdout}")
        corpus = Path(__file__).resolve().parents[1] / "referencias"
        names = ("dvbb01.r", "dvcs05b.r", "dvcs05c.r", "dvpd01t.r")
        corpus_files = [corpus / name for name in names]
        missing = [str(path) for path in corpus_files if not path.is_file()]
        self.assertFalse(missing, f"missing reference R-code: {missing}")
        for path in [*holdout_files, *corpus_files]:
            with self.subTest(file=str(path)):
                self._compare_file(path)


if __name__ == "__main__":
    unittest.main()
