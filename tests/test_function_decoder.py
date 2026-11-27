"""Opt-in regression tests for the externally frozen function-expression rule."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import time
import unittest
from unittest.mock import patch

from progress_decompiler.function_decoder import RCode, Refused, decode_functions, decode_procedures, tname


def _evidence_root() -> Path:
    return Path(os.environ.get("USERPROFILE", Path.home())) / "Documents" / "progress-r-evidence"


def _load_rule():
    path = _evidence_root() / "stage37-batch-programs" / "expr-37" / "decode-rule-v14.py"
    spec = importlib.util.spec_from_file_location("frozen_function_decode_rule_v14", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load frozen rule: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


EVIDENCE_DATASET_MINIMUMS = {
    "expr-15": 35, "expr-17": 30, "expr-17b": 14, "expr-18": 18,
    "expr-18b": 9, "expr-18c": 5, "expr-18d": 6, "expr-18e": 5,
    "expr-18f": 4, "expr-18g": 2, "holdout-17": 11, "holdout-18": 13,
    "holdout-19": 13, "holdout-20": 11, "holdout-20b": 1, "expr-20": 10,
    "expr-20b": 6, "expr-20c": 5, "expr-20d": 24, "holdout-21": 13,
    "expr-21": 12, "expr-21b": 9, "expr-21c": 7, "expr-21d": 6,
    "holdout-22": 12, "expr-23": 9, "expr-23b": 8, "holdout-23": 14,
    "expr-24": 8, "expr-24b": 7, "expr-24c": 6, "expr-24d": 12,
    "expr-24e": 4, "holdout-24": 14,
    "expr-25": 9, "expr-25b": 8, "expr-25c": 3, "holdout-25": 12,
}
REFERENCE_RCODE_NAMES = (
    "dvbb01.r", "dvcs05b.r", "dvcs05c.r", "dvpd01t.r", "dvcd14.r",
    "dvwm05.r", "es00121.r", "dvcr11.r", "dvwm11rp.r", "dvwm11rpatt.r",
)


def _require_evidence_files(test: unittest.TestCase, root: Path) -> dict[str, list[Path]]:
    by_dataset = {}
    for dataset, minimum in EVIDENCE_DATASET_MINIMUMS.items():
        files = sorted((root / dataset / "artifacts" / "normal").glob("*/1/program.r"))
        test.assertGreaterEqual(len(files), minimum,
                                f"{dataset}: expected at least {minimum} run-1 R-code files, found {len(files)}")
        empty = [str(path) for path in files if not path.is_file() or path.stat().st_size == 0]
        test.assertFalse(empty, f"{dataset}: missing/empty R-code artifacts: {empty}")
        by_dataset[dataset] = files
    return by_dataset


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

    def test_decode_procedures_without_signatures_is_empty(self):
        data = bytearray(128); data[0x50:0x54] = (1).to_bytes(4, "little")
        self.assertEqual([], decode_procedures(bytes(data)))

    def test_procedure_without_parameters_is_accepted_by_entry_parser(self):
        data = bytearray(256); data[0x50:0x54] = (1).to_bytes(4, "little")
        data[128:144] = b"\x00PROC Empty 1,,\x00"
        rcode = RCode(bytes(data))
        self.assertEqual({"Empty": [{"params": [], "raw": "1,,"}]}, rcode.proc_signatures())
        entries, frames, _ = rcode._proc_entries(0, {"params": []}, "Empty")
        self.assertEqual(([], [], 0xE0), (entries, frames, _))

    def test_procedure_parameter_ref_out_of_frame_is_refused(self):
        data = bytearray(128); data[0x50:0x54] = (1).to_bytes(4, "little")
        data[18] = 0x22; data[22:24] = (24).to_bytes(2, "little")
        data[34:36] = (6).to_bytes(2, "little")
        rcode = self._valid_rcode(data)
        rcode._frame = 5; rcode._names = {}; rcode._locals = {}; rcode._nparams = 0
        rcode.pool = 0
        rcode.sB = 128
        with self.assertRaisesRegex(Refused, "outside function frame"):
            rcode.expr(16, {})

    def test_procedure_ambiguous_code_bases_are_refused(self):
        rcode = self._valid_rcode(bytearray(1024))
        rcode.stmt_base = 0x100
        rcode.line_entry = lambda _name: [1]
        rcode._proc_base_ok = lambda _base, _trailer: True
        rcode._proc_entries = lambda base, _sig, _name: ([(2, 1)], 1, base + 0x100)
        rcode._line_at = lambda _pos: 1
        original_u32 = rcode.u32
        rcode.u32 = lambda pos: 0x80017FFF if pos in (0x160, 0x164) else original_u32(pos)
        with self.assertRaisesRegex(Refused, "2 code base candidates"):
            rcode.proc_base("P", {"params": [{}]}, 0x300)

    def test_procedure_non_no_undo_record_is_refused(self):
        data = bytearray(512)
        data[0x50:0x54] = (400).to_bytes(4, "little")
        data[88 + 16:88 + 20] = (100).to_bytes(4, "little")
        data[119] = 0; data[120:122] = b"P\x00"
        data[132:136] = (8).to_bytes(4, "little")  # f[1] = record-relative name position + 4
        data[140:144] = (1).to_bytes(4, "little")  # f[3] != 0 => not NO-UNDO form
        rcode = RCode(bytes(data))
        with self.assertRaisesRegex(Refused, "record crosses segment A|record shape"):
            rcode.proc_record("P")

    def test_procedure_name_record_must_fit_entire_signature_region(self):
        data = bytearray(512)
        data[0x50:0x54] = (400).to_bytes(4, "little")  # k = 112
        data[104:108] = (16).to_bytes(4, "little")  # sA = 16, region [112, 128)
        data[125] = 0
        data[126:128] = b"P\x00"  # name fits, six-field record does not
        data[138:142] = (14).to_bytes(4, "little")
        rcode = RCode(bytes(data))
        with self.assertRaisesRegex(Refused, "0 name records"):
            rcode.proc_record("P")

    def test_procedure_return_recognition_rejects_node_crossing_pool_limit(self):
        data = bytearray(256)
        rcode = self._valid_rcode(data)
        rcode._proc = True
        rcode._fname, rcode._names = "P", {}
        rcode.pool, rcode.sB = 64, 24
        rcode._is_block_at = lambda _pos: False
        rcode._inline_assign = lambda _pos: None
        pos = 16
        for offset, value in ((0, 0x4F), (4, 1), (8, 0), (12, 8), (16, 0xFFFF), (20, 0xE880)):
            data[pos + offset:pos + offset + 4] = value.to_bytes(4, "little")
        data[72 + 2] = 0x25
        data[72 + 6:72 + 8] = (0x20).to_bytes(2, "little")
        rcode.d = bytes(data)
        with self.assertRaisesRegex(Refused, "return expression node outside pool"):
            rcode._stmt(pos, 0)

    def test_procedure_return_string_node_near_pool_end_uses_real_node_size(self):
        data = bytearray(256)
        rcode = self._valid_rcode(data)
        rcode._proc = True
        rcode._fname, rcode._names = "P", {}
        rcode.pool, rcode.sB, rcode.txs = 64, 32, 180
        rcode._is_block_at = lambda _pos: False
        rcode._inline_assign = lambda _pos: None
        pos, n = 16, 72
        for offset, value in ((0, 0x4F), (4, 1), (8, 0), (12, 8), (16, 0xFFFF), (20, 0xE880)):
            data[pos + offset:pos + offset + 4] = value.to_bytes(4, "little")
        data[n] = 1
        data[n + 2] = 0x98
        data[n + 6:n + 8] = (24).to_bytes(2, "little")
        data[n + 16:n + 20] = (4).to_bytes(4, "little")
        data[n + 20:n + 24] = (1).to_bytes(4, "little")
        data[180:184] = b"TXS\x00"
        data[184] = ord("x")
        rcode.d = bytes(data)
        statement, _ = rcode._stmt(pos, 0)
        self.assertEqual(("PRETURN", 1, '"x"'), statement)

    def test_procedure_body_must_stop_at_record_trailer(self):
        rcode = self._valid_rcode(bytearray(1024))
        rcode.proc_record = lambda _name: (0, (0, 0x250))
        rcode.proc_base = lambda _name, _sig, _trailer: 0x100
        rcode._proc_entries = lambda _base, _sig, _name: ([(2, 5)], [5], 0x200)
        rcode._proc_areas = lambda *_args: {5: ("n", 1)}
        rcode._proc_inits = lambda *_args: {}
        rcode._seq = lambda _start, _last, _depth, **_kw: ([('ASSIGN', 1, 'p', '1')], 0x351)
        with self.assertRaisesRegex(Refused, "body does not end at the record trailer"):
            rcode.procedure("P", {"params": [{"name": "p", "type": 4, "mode": 1, "extent": 0}]})

    def test_procedure_renderer_distinguishes_empty_and_value_return(self):
        base = {"kind": "PROCEDURE", "name": "P", "params": [], "locals": {}, "labels": set()}
        from progress_decompiler.function_decoder import render
        self.assertIn("RETURN.\nEND PROCEDURE.", render(dict(base, body=[("PRETURN", 1, None)])))
        self.assertIn('RETURN "x".\nEND PROCEDURE.', render(dict(base, body=[("PRETURN", 1, '"x"')])))

    def test_unknown_input_is_refused(self):
        with self.assertRaises(Refused):
            decode_functions(b"not an R-code file")

    def test_unknown_type_is_refused(self):
        with self.assertRaisesRegex(Refused, "unsupported data type"):
            tname(999)

    def test_decode_functions_orders_decoded_by_block_offset(self):
        with patch("progress_decompiler.function_decoder.RCode") as constructor, \
             patch("progress_decompiler.function_decoder.render", side_effect=lambda fn: fn["name"]):
            rcode = constructor.return_value
            rcode.signatures.return_value = {"later": [{}], "earlier": [{}], "duplicate": [{}, {}]}
            rcode.function.side_effect = lambda name, sig: {
                "name": name, "block": {"later": 200, "earlier": 100}[name], "statements": []
            }
            result = decode_functions(b"ignored")
        self.assertEqual(["earlier", "later", "duplicate"], [item["name"] for item in result])

    def test_v3_decimal_expression_negative_2_75(self):
        data = bytearray(512)
        data[0x50:0x54] = (256).to_bytes(4, "little")
        rcode = RCode(bytes(data))
        rcode.sB = 256
        o = rcode.pool
        data[o] = 5
        data[o + 1] = 0
        data[o + 2] = 0x25
        data[o + 6:o + 8] = (30).to_bytes(2, "little")
        data[o + 19] = 5
        data[o + 22:o + 24] = (0).to_bytes(2, "little")
        data[o + 24:o + 27] = bytes((0, 3, 2))
        data[o + 27:o + 30] = bytes((2, 7, 5))
        rcode.d = bytes(data)
        self.assertEqual("-2.75", rcode.expr(o, {}))

    def test_v3_inconsistent_call_node_size_is_refused(self):
        data = bytearray(512)
        data[0x50:0x54] = (256).to_bytes(4, "little")
        rcode = RCode(bytes(data))
        rcode.sB = 256
        rcode.callees = ["callee"]
        o = rcode.pool
        data[o + 1] = 3
        data[o + 2] = 0xED
        data[o + 6:o + 8] = (0x60).to_bytes(2, "little")
        data[o + 0x10:o + 0x14] = (0).to_bytes(4, "little")
        data[o + 0x18:o + 0x1c] = (0).to_bytes(4, "little")
        rcode.d = bytes(data)
        with self.assertRaisesRegex(Refused, "call node size mismatch"):
            rcode.expr(o, {})

    def test_v5_reference_outside_function_frame_is_refused(self):
        rcode = RCode.__new__(RCode)
        data = bytearray(64)
        data[10] = 0x22
        data[14:16] = (24).to_bytes(2, "little")
        data[24:26] = (8).to_bytes(2, "little")
        rcode.d = bytes(data)
        rcode.pool, rcode.sB, rcode._frame = 0, 64, 7
        with self.assertRaisesRegex(Refused, "reference outside function frame"):
            rcode.expr(8, {})

    def test_v5_invalid_variable_table_entry_is_refused(self):
        rcode = RCode.__new__(RCode)
        rcode.d = bytes(32)
        with self.assertRaisesRegex(Refused, "variable table entry"):
            rcode._vt_value(4, 4)

    def test_v5_leave_outside_iterating_block_is_refused(self):
        rcode = RCode.__new__(RCode)
        rcode._stack = []
        rcode._fname = "F"
        with self.assertRaisesRegex(Refused, "outside an iterating block"):
            rcode._jump("LEAVE", 1, 1)

    def test_v5_assign_target_outside_frame_is_refused(self):
        rcode = RCode.__new__(RCode)
        data = bytearray(256)
        data[0:4] = (0x9d).to_bytes(4, "little")
        data[4:8] = (1).to_bytes(4, "little")
        data[24:26] = (8).to_bytes(2, "little")
        rcode.d = bytes(data)
        rcode.stmt_base, rcode._frame, rcode._fname = 0, 7, "F"
        with self.assertRaisesRegex(Refused, "ASSIGN target outside function frame"):
            rcode._stmt(0, 0)

    def test_v5_assign_pair_target_outside_frame_is_refused(self):
        rcode = RCode.__new__(RCode)
        data = bytearray(512)
        data[0:4] = (0x9c).to_bytes(4, "little")
        data[4:8] = (1).to_bytes(4, "little")
        data[12:16] = (260).to_bytes(4, "little")
        data[20:24] = (1).to_bytes(4, "little")
        data[266:268] = (8).to_bytes(2, "little")
        rcode.d = bytes(data)
        rcode.stmt_base, rcode._frame, rcode._fname = 0, 7, "F"
        with self.assertRaisesRegex(Refused, "ASSIGN target outside function frame"):
            rcode._stmt(0, 0)

    def test_v5_block_with_wrong_signature_is_refused(self):
        rcode = RCode.__new__(RCode)
        rcode.d = bytes(256)
        rcode.stmt_base, rcode._fname = 0, "F"
        with self.assertRaisesRegex(Refused, "block frame signature"):
            rcode._block(0, 0)

    def test_expression_node_must_fit_pool(self):
        rcode = RCode.__new__(RCode)
        data = bytearray(128)
        data[46:48] = (20).to_bytes(2, "little")
        rcode.d, rcode.pool, rcode.sB = bytes(data), 32, 24
        for offset in (31, 40, 54):
            with self.subTest(offset=offset), self.assertRaisesRegex(Refused, "node outside pool"):
                rcode.expr(offset, {})

    @staticmethod
    def _hostile_expression(opcode, size, *, arity=0, pool_size=64):
        rcode = RCode.__new__(RCode)
        data = bytearray(160)
        data[64] = 0x10; data[65] = arity; data[66] = opcode
        data[70:72] = size.to_bytes(2, "little")
        rcode.d, rcode.pool, rcode.sB, rcode.txs = bytes(data), 64, pool_size, -1
        rcode._frame, rcode._names, rcode._locals, rcode._nparams = 1, {}, {}, 0
        return rcode, data

    def test_expression_rejects_truncated_string_node_before_field_reads(self):
        rcode, _ = self._hostile_expression(0x98, 8)
        with self.assertRaisesRegex(Refused, "truncated opcode 0x98"):
            rcode.expr(64, {})

    def test_expression_rejects_integer_constant_shorter_than_value_field(self):
        rcode, data = self._hostile_expression(0x25, 24)
        data[83] = 4  # dtype INTEGER
        rcode.d = bytes(data)
        with self.assertRaisesRegex(Refused, "truncated integer constant"):
            rcode.expr(64, {})

    def test_expression_rejects_truncated_reference_node(self):
        rcode, _ = self._hostile_expression(0x22, 8)
        with self.assertRaisesRegex(Refused, "truncated opcode 0x22"):
            rcode.expr(64, {})

    def test_expression_rejects_child_outside_pool(self):
        rcode, data = self._hostile_expression(0x13, 16, arity=1, pool_size=16)
        data[72:74] = (32).to_bytes(2, "little")
        rcode.d = bytes(data)
        with self.assertRaisesRegex(Refused, "child outside node"):
            rcode.expr(64, {})

    def test_expression_rejects_string_outside_file(self):
        rcode, data = self._hostile_expression(0x98, 24)
        rcode.txs = 100
        data[80:84] = (1000).to_bytes(4, "little")
        data[84:88] = (4).to_bytes(4, "little")
        rcode.d = bytes(data)
        with self.assertRaisesRegex(Refused, "string outside text segment"):
            rcode.expr(64, {})

    def test_expression_rejects_self_referential_child(self):
        rcode, data = self._hostile_expression(0x13, 16, arity=1)
        data[72:74] = (0).to_bytes(2, "little")
        rcode.d = bytes(data)
        with self.assertRaisesRegex(Refused, "child outside node"):
            rcode.expr(64, {})

    def test_expression_rejects_overlapping_sibling_nodes(self):
        rcode, data = self._hostile_expression(0x00, 24, arity=2)
        data[72:74] = (16).to_bytes(2, "little")
        data[74:76] = (16).to_bytes(2, "little")
        data[80:82] = (0x10).to_bytes(2, "little")
        data[86:88] = (8).to_bytes(2, "little")
        rcode.d = bytes(data)
        with self.assertRaisesRegex(Refused, "overlapping child nodes"):
            rcode.expr(64, {})

    def test_exponential_shared_child_repro_is_refused_under_one_second(self):
        rcode, _ = self._hostile_expression(0x00, 260, arity=2, pool_size=260)
        data = bytearray(260)
        # 19 nested binary levels each point twice to same next-level subtree.
        current = 0
        for level in range(19):
            remaining = 260 - level * 12
            data[current + 2] = 0x00
            data[current + 1] = 2
            data[current + 6:current + 8] = remaining.to_bytes(2, "little")
            data[current + 8:current + 10] = (12).to_bytes(2, "little")
            data[current + 10:current + 12] = (12).to_bytes(2, "little")
            current += 12
        data[current + 2] = 0x25
        data[current + 6:current + 8] = (32).to_bytes(2, "little")
        data[current + 19] = 4
        data[current + 24:current + 32] = (1).to_bytes(8, "little")
        rcode.d, rcode.pool, rcode.sB = bytes(data), 0, 260
        started = time.perf_counter()
        with self.assertRaisesRegex(Refused, "overlapping child nodes"):
            rcode.expr(0, {})
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, 1.0, f"refusal took {elapsed:.6f}s")

    def test_expression_node_budget_is_enforced(self):
        def tree(level):
            if level == 0:
                leaf = bytearray(24)
                leaf[0] = 5
                leaf[2] = 0x25
                leaf[6:8] = (24).to_bytes(2, "little")
                leaf[19] = 5
                leaf[22:24] = (2).to_bytes(2, "little")
                return leaf
            children = [tree(level - 1) for _ in range(3)]
            node = bytearray(14)
            node[0], node[1], node[2] = 1, 3, 0x16
            offset = 14
            for index, child in enumerate(children):
                node[8 + 2 * index:10 + 2 * index] = offset.to_bytes(2, "little")
                node.extend(child)
                offset += len(child)
            node[6:8] = len(node).to_bytes(2, "little")
            return node

        payload = tree(6)
        rcode = RCode.__new__(RCode)
        data = bytearray(64) + payload
        rcode.pool, rcode.sB, rcode.txs = 64, len(payload), -1
        rcode.d = bytes(data)
        with self.assertRaisesRegex(Refused, "expression node budget exceeded"):
            rcode.expr(64, {})

    def test_expression_text_budget_is_enforced(self):
        text = b"x" * (64 * 1024 + 1)
        data = bytearray(100 + len(text))
        data[64 + 2] = 0x98
        data[64 + 6:64 + 8] = (24).to_bytes(2, "little")
        data[64 + 16:64 + 20] = (4).to_bytes(4, "little")
        data[64 + 20:64 + 24] = len(text).to_bytes(4, "little")
        data[96:100] = b"TXS\x00"
        data[100:] = text
        rcode = RCode.__new__(RCode)
        rcode.d, rcode.pool, rcode.sB, rcode.txs = bytes(data), 64, 24, 96
        with patch.object(rcode, "bytes_at", side_effect=AssertionError("literal copied before budget check")):
            with self.assertRaisesRegex(Refused, "expression text budget exceeded"):
                rcode.expr(64, {})

    def test_assign_target_type_must_match_parameter_and_local(self):
        rcode = RCode.__new__(RCode)
        rcode._names, rcode._locals, rcode._param_types = {2: "p", 3: "lv3"}, {3: 4}, {2: 4}
        for slot in (2, 3):
            with self.subTest(slot=slot), self.assertRaisesRegex(Refused, "target type mismatch"):
                rcode._target(slot, 1)

    def test_statement_offsets_reject_duplicates_and_reverse_order(self):
        rcode = RCode.__new__(RCode)
        rcode._statement_offsets = [20]
        for offset in (20, 19):
            with self.subTest(offset=offset), self.assertRaisesRegex(Refused, "not strictly increasing"):
                rcode._stmt(offset, 0)

    def test_forward_without_line_entry_is_refused(self):
        rcode = RCode.__new__(RCode)
        rcode.d = b'\0Foo\0' + bytes(100)
        rcode.A, rcode.sA = 0, 16
        with self.assertRaisesRegex(Refused, 'line table entry for Foo: 0 candidates'):
            rcode.block('Foo')

    def test_forward_two_structural_candidates_are_refused(self):
        rcode = RCode.__new__(RCode)
        rcode.d = bytes(256)
        rcode.stmt_base = 0
        with patch.object(rcode, '_named_block', return_value=[]), patch.object(rcode, 'name_position', return_value=4), \
             patch.object(rcode, 'line_entry', return_value=[1]), patch.object(rcode, '_structural_blocks', return_value=[1, 2]), \
             patch.object(rcode, '_fields_ok', return_value=16), patch.object(rcode, 'u32', return_value=1):
            with self.assertRaisesRegex(Refused, '2 unnamed candidates'):
                rcode.block('Foo')

    def test_duplicate_name_positions_are_refused(self):
        rcode = RCode.__new__(RCode)
        rcode.d, rcode.A, rcode.sA = b'\0Foo\0\0Foo\0', 0, 10
        with self.assertRaisesRegex(Refused, '2 positions in segment A'):
            rcode.name_position('Foo')

    def test_ambiguous_inline_assign_is_refused(self):
        rcode = RCode.__new__(RCode)
        data = bytearray(256)
        for n in (1, 2):
            q = n * 0x30 + 0x10
            data[q:q+4] = (0x9c).to_bytes(4, 'little')
            data[q+20:q+24] = n.to_bytes(4, 'little')
        rcode.d, rcode.stmt_base, rcode._fname = bytes(data), 0, 'F'
        with self.assertRaisesRegex(Refused, 'ambiguous inline ASSIGN'):
            rcode._inline_assign(0)

    def test_entry_arity_four_is_refused(self):
        # v12 accepts ENTRY/3 (see test_function_decoder_v12); other arities stay refused.
        rcode = RCode.__new__(RCode)
        data = bytearray(64)
        data[1:3] = bytes((4, 0x54))
        data[6:8] = (32).to_bytes(2, 'little')
        rcode.d, rcode.pool, rcode.sB = bytes(data), 0, 64
        with self.assertRaisesRegex(Refused, 'opcode 0x54/4'):
            rcode.expr(0, {})

    def test_if_then_do_accepts_three_commands(self):
        rcode = RCode.__new__(RCode)
        rcode.stmt_base, rcode._fname, rcode._ends, rcode._stack = 0, "F", [], []
        rcode.d = bytes(512)
        values = {0x60: 0x80017FFF, 0x44: 1, 0x84: 1, 0x4C: 5}
        rcode.u32 = lambda pos: values.get(pos, 0)
        rcode.u16 = lambda pos: 1
        expected = [("ASSIGN", 2, "a", "1"), ("ASSIGN", 3, "b", "2"), ("RETURN", 4, "0")]
        with patch.object(rcode, "_is_trailer", return_value=False), patch.object(rcode, "_line_at", side_effect=[2, 3, 4, 6]), \
             patch.object(rcode, "_stmt", side_effect=[(st, 200 + 32 * i) for i, st in enumerate(expected)]):
            block, after = rcode._block(0, 0)
        self.assertEqual(expected, block[3])
        self.assertEqual(264, after)

    def test_command_at_line_end_is_not_accepted_as_block_terminator(self):
        rcode = RCode.__new__(RCode)
        rcode._fname, rcode._ends = "F", []
        with patch.object(rcode, "_is_trailer", return_value=False), patch.object(rcode, "_line_at", return_value=5):
            with self.assertRaisesRegex(Refused, "statement on the END line"):
                rcode._seq_endline(0, 5, 0)

    def test_unreachable_statement_after_return_is_refused(self):
        rcode = RCode.__new__(RCode)
        rcode._fname, rcode.stmt_base, rcode._frame = "F", 0, 1
        rcode.callees = []
        rcode.signatures = lambda: {"F": [None]}
        rcode.block = lambda name: (0, 0)
        rcode.frame_id = lambda name: 1
        rcode.stmt_base = 0
        rcode._seq = lambda *args: ([("RETURN", 1, "0"), ("ASSIGN", 2, "x", "1")], 0)
        with self.assertRaises(Refused):
            rcode.function("F", {"params": [], "ret": 4})

    def test_non_contiguous_when_case_is_refused(self):
        rcode = RCode.__new__(RCode)
        rcode.d, rcode.stmt_base, rcode._fname = bytes(256), 0, "F"
        rcode._names = {}
        rcode._statement_offsets = []
        rcode.pool = 0
        # Exercise CASE's WHEN-chain parser, where contiguity is validated.
        rcode._fname = "F"
        rcode._statement_offsets = []
        rcode.u32 = lambda pos: {12: 0, 16: 40, 20: 0, 24: 1, 28: 0, 32: 0,
                                  36: 200, 40: 0, 44: 1, 48: 0, 56: 0, 64: 0}.get(pos, 0)
        with patch.object(rcode, "expr", return_value="x"), patch.object(rcode, "_branch", return_value=(("RETURN", 1, "0"), 100)), patch.object(rcode, "_lands", return_value=True):
            with self.assertRaisesRegex(Refused, "contiguous"):
                rcode._case(0, 1, 0)

    def test_repeat_nonstandard_handler_is_refused(self):
        rcode = RCode.__new__(RCode)
        rcode._fname, rcode.stmt_base, rcode.d = "F", 0, bytes(512)
        rcode._stack, rcode._ends = [], []
        values = {0x60: 0x80017FFF, 0x44: 1, 0x84: 1, 0x7C: 0x200, 0x18: 152, 0x70: 0x100}
        with patch.object(rcode, "u32", side_effect=lambda pos: values.get(pos, 0)), patch.object(rcode, "u16", return_value=1):
            with self.assertRaisesRegex(Refused, "non-default condition handler"):
                rcode._block(0, 0)

    def test_repeat_transaction_is_refused(self):
        rcode = RCode.__new__(RCode)
        rcode._fname, rcode.stmt_base, rcode.d = "F", 0, bytes(512)
        rcode._stack, rcode._ends = [], []
        values = {0x60: 0x80017FFF, 0x44: 1, 0x84: 1, 0x7C: 0x200, 0x18: 152, 0x70: 0x101}
        with patch.object(rcode, "u32", side_effect=lambda pos: values.get(pos, 0)), patch.object(rcode, "u16", return_value=1):
            with self.assertRaisesRegex(Refused, "block flags 0x101"):
                rcode._block(0, 0)

    def test_do_with_handler_is_refused(self):
        rcode = RCode.__new__(RCode)
        rcode._fname, rcode.stmt_base, rcode.d = "F", 0, bytes(512)
        rcode._stack, rcode._ends = [], []
        values = {0x60: 0x80017FFF, 0x44: 1, 0x84: 1, 0x7C: 0x200, 0x18: 152}
        with patch.object(rcode, "u32", side_effect=lambda pos: values.get(pos, 0)), patch.object(rcode, "u16", return_value=1):
            with self.assertRaisesRegex(Refused, "block flags"):
                rcode._block(0, 0)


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
        actual_by_name = {item["name"]: item for item in actual}
        self.assertEqual(set(signatures), set(actual_by_name))
        for name, sigs in signatures.items():
            item = actual_by_name[name]
            if len(sigs) != 1:
                with self.subTest(file=str(path), function=name):
                    self.assertEqual(("refused", "duplicate signatures"), (item["status"], item["reason"]))
                continue
            try:
                function = rcode.function(name, sigs[0])
                # v6 render accepts signature/declaration details in the same
                # returned function object; compare canonical ABL, not internals.
                result = ("decoded", self.rule.render(function))
            except self.rule.Refused as exc:
                result = ("refused", str(exc))
            with self.subTest(file=str(path), function=name):
                self.assertEqual(result, (item["status"], item["abl"] if item["status"] == "decoded" else item["reason"]))
                if item["status"] == "decoded":
                    self.assertTrue(item["statement_offsets"])
                    self.assertTrue(all(isinstance(offset, int) and 0 <= offset < len(data) for offset in item["statement_offsets"]))

    def test_expr_runs_holdouts_and_named_reference_corpus(self):
        root = _evidence_root()
        by_dataset = _require_evidence_files(self, root)
        evidence_files = [path for files in by_dataset.values() for path in files]
        corpus = Path(__file__).resolve().parents[1] / "referencias"
        corpus_files = [corpus / name for name in REFERENCE_RCODE_NAMES]
        missing = [str(path) for path in corpus_files if not path.is_file() or path.stat().st_size == 0]
        self.assertFalse(missing, f"missing reference R-code: {missing}")
        for path in [*evidence_files, *corpus_files]:
            with self.subTest(file=str(path)):
                self._compare_file(path)

    def test_procedures_match_frozen_v14_and_corpus_inventory(self):
        root = _evidence_root()
        by_dataset = _require_evidence_files(self, root)
        files = [path for paths in by_dataset.values() for path in paths]
        corpus = Path(__file__).resolve().parents[1] / "referencias"
        named_corpus = [corpus / name for name in REFERENCE_RCODE_NAMES]
        missing = [str(path) for path in named_corpus if not path.is_file() or path.stat().st_size == 0]
        self.assertFalse(missing, f"missing/empty named corpus R-code: {missing}")
        files.extend(path for path in corpus.rglob("*.r") if b"\x00PROC " in path.read_bytes())
        self.assertTrue(files, "no procedure R-code evidence found")
        frozen_corpus_decoded = set()
        for path in sorted(set(files)):
            data = path.read_bytes(); oracle = self.rule.RCode(data)
            sigs = oracle.proc_signatures()
            actual = {item["name"]: item for item in decode_procedures(data)}
            self.assertEqual(set(sigs), set(actual), str(path))
            for name, entries in sigs.items():
                item = actual[name]
                if len(entries) != 1:
                    self.assertEqual(("refused", "duplicate signatures"), (item["status"], item["reason"])); continue
                try:
                    expected = ("decoded", self.rule.render(oracle.procedure(name, entries[0])))
                except self.rule.Refused as exc:
                    expected = ("refused", str(exc))
                if expected[0] == "decoded" and path.is_relative_to(corpus):
                    frozen_corpus_decoded.add((path.stem.casefold(), name.casefold()))
                got = (item["status"], item.get("abl") if item["status"] == "decoded" else item.get("reason"))
                with self.subTest(file=str(path), procedure=name): self.assertEqual(expected, got)
        self.assertEqual(452, len(frozen_corpus_decoded),
                         "frozen v14 rule must derive 452 decoded corpus procedures (v13: 306, v12: 306, v11: 166, v10: 28)")
        self.assertTrue({("dvcs04", "main"), ("dvcs04at", "main"),
                         ("es00121", "pi-excel-estilo")} <= frozen_corpus_decoded)

    def test_expr24e_pi_out_and_pi_chr_render_parameter_initial(self):
        root = _evidence_root() / "expr-24e" / "artifacts" / "normal"
        for case, expected in (("pi_out", "INITIAL 4."), ("pi_chr", 'INITIAL "q".')):
            path = root / case / "1" / "program.r"
            self.assertTrue(path.is_file() and path.stat().st_size > 0,
                            f"missing/empty expr-24e {case} program.r: {path}")
            decoded = decode_procedures(path.read_bytes())
            self.assertEqual(1, len(decoded), f"{case}: expected one decoded procedure")
            self.assertEqual("decoded", decoded[0]["status"], case)
            self.assertIn(expected, decoded[0]["abl"], case)


if __name__ == "__main__":
    unittest.main()
