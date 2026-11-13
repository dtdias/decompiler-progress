"""Synthetic byte fixtures for v10 RUN and procedure decoding boundaries."""
import struct
import unittest

from progress_decompiler.function_decoder import RCode, Refused


def put(data, offset, fmt, *values):
    struct.pack_into("<" + fmt, data, offset, *values)


class FunctionDecoderV10Tests(unittest.TestCase):
    @staticmethod
    def decoder(signature=b"PROC Target ,"):
        data = bytearray(0x600)
        data[0x500:0x500 + len(signature) + 1] = signature + b"\0"
        rc = RCode.__new__(RCode)
        rc.d = bytes(data)
        rc.stmt_base, rc.pool, rc.sB, rc.k = 0x100, 0x300, 0x100, 0
        rc._fname, rc._names = "Caller", {}
        rc._proc_sigs = None
        return rc

    @staticmethod
    def run_fixture(signature=b"PROC Target ,,1 p 4 0", mode=1, dtype=4,
                    target_type=4, root_type=4, name_root_type=1, name_op=0x25,
                    corrupt=None, link=None):
        rc = FunctionDecoderV10Tests.decoder(signature)
        data = bytearray(rc.d)
        pos, pool = 0x100, rc.pool
        # RUN header; evaluation/name, one descriptor, then its expression.
        put(data, pos, "14I", 0x2F, 7, 0, 0x38, 0x50, 0, 0, 0, 1, 0, 0, 0, 0, 0)
        ev = pos + 0x38
        put(data, ev, "6I", 0x33, 0xFFFFFFFF, 0, 0x20, 0, 0)
        put(data, pool + 0x20, "BB", name_root_type, 1)
        data[pool + 0x22] = name_op
        put(data, pool + 0x26, "H", 32)
        put(data, pool + 0x30, "H", 6)
        data[pool + 0x20 + 19] = 1
        data[pool + 0x38:pool + 0x3E] = b"Target"
        d = pos + 0x50
        put(data, d, "10I", mode, d + 0x28 - rc.stmt_base, 0 if mode == 1 else d + 0x40 - rc.stmt_base,
            0, 0, dtype << 16, 0, 0, 0, 0)
        q = d + 0x28
        put(data, q, "6I", 0x33, 0xFFFFFFFF, 0, 0x60, 0, 0)
        # INPUT literal or OUTPUT/INPUT-OUTPUT parameter reference.
        o = pool + 0x60
        put(data, o, "BB", root_type, 0); data[o + 2] = 0x25
        put(data, o + 6, "H", 32)
        data[o + 19] = 4
        put(data, o + 22, "H", 0)
        put(data, o + 24, "q", 5)
        if mode in (2, 4):
            data[o] = target_type
            data[o + 2] = 0x22
            put(data, o + 16, "HHH", 0, 2, target_type)
            put(data, q + 0x18, "12I", 0x24, 7, 0, q + 0x48 - rc.stmt_base,
                0, 1, 0, 0xFFFF, 0, 0x4FF, 0, 0)
            put(data, q + 0x48, "16I", 0x2000, dtype, 2, 0, 0, 2 << 16,
                0, 0, 0, 0, 0, 0, 0, 0, 0, 0x200)
            rc._frames = {0: ("n", 1)}
            rc._names = {(0, 2): "out"}
            rc._locals, rc._proc, rc._nparams = {}, True, 0
            rc._param_types = {(0, 2): target_type}
        if link is not None:
            put(data, q + 20, "I", link)
        if corrupt:
            corrupt(data, pos, d, q, pool)
        rc.d = bytes(data)
        rc._proc_sigs = rc.proc_signatures()
        return rc, pos

    def test_run_sequential_parser_accepts_valid_input_and_outside_terminal_link(self):
        rc, pos = self.run_fixture()
        # No next descriptor; terminal link may point after the command.
        data = bytearray(rc.d)
        put(data, pos + 0x50 + 0x28 + 20, "I", 0x200 - rc.stmt_base)
        rc.d = bytes(data)
        self.assertEqual(("RUN", 7, "Target", [("INPUT", "5")]), rc._run(pos, 7)[0])

    def test_run_accepts_output_and_input_output_parameter_references(self):
        for mode, proc_mode, keyword in ((2, 2, "OUTPUT"), (4, 3, "INPUT-OUTPUT")):
            rc, pos = self.run_fixture(signature=f"PROC Target ,,{proc_mode} p 4 0".encode(), mode=mode)
            result, _after = rc._run(pos, 7)
            self.assertEqual(("RUN", 7, "Target", [(keyword, "out")]), result)

    def test_run_bad_fields_and_pointers_refused(self):
        for mutate in (
            lambda d, p, a, q, pool: put(d, p + 20, "I", 9),
            lambda d, p, a, q, pool: put(d, p + 12, "I", 0x7FFFFFFF),
            lambda d, p, a, q, pool: put(d, a + 4, "I", 0),
            lambda d, p, a, q, pool: put(d, a + 4, "I", a - 0x100),
        ):
            rc, pos = self.run_fixture(corrupt=mutate)
            with self.subTest(mutate=mutate), self.assertRaises(Refused):
                rc._run(pos, 7)

    def test_run_noninternal_and_nonconstant_target_refused(self):
        rc, pos = self.run_fixture(signature=b"PROC Other ,")
        with self.assertRaisesRegex(Refused, "not exactly one internal"):
            rc._run(pos, 7)

    def test_run_name_requires_character_root_and_payload_types(self):
        rc, pos = self.run_fixture(name_root_type=4)
        with self.assertRaisesRegex(Refused, "RUN name root type 4 != CHARACTER type 1"):
            rc._run(pos, 7)
        rc, pos = self.run_fixture(name_root_type=5)
        with self.assertRaisesRegex(Refused, "RUN name root type 5 != CHARACTER type 1"):
            rc._run(pos, 7)

    def test_run_name_requires_constant_node_shape_and_pool_bounds(self):
        for mutate, message in (
            (lambda d, pos, node: d.__setitem__(node + 1, 0), "not a constant name"),
            (lambda d, pos, node: put(d, pos + 0x38 + 12, "I", 0x200), "RUN name node bounds"),
            (lambda d, pos, node: put(d, node + 6, "H", 0xFFFF), "RUN name length"),
        ):
            rc, pos = self.run_fixture()
            data = bytearray(rc.d)
            node = rc.pool + 0x20
            mutate(data, pos, node)
            rc.d = bytes(data)
            with self.subTest(message=message), self.assertRaisesRegex(Refused, message):
                rc._run(pos, 7)
        rc, pos = self.run_fixture(name_op=0x22)
        with self.assertRaisesRegex(Refused, "not a constant name"):
            rc._run(pos, 7)

    def test_run_target_uses_lower_not_unicode_casefold(self):
        rc, pos = self.run_fixture(signature=b"PROC ss ,")
        data = bytearray(rc.d)
        put(data, rc.pool + 0x30, "H", 1)
        data[rc.pool + 0x38] = 0xE1  # CP850 ß; lower() != casefold() mapping to "ss".
        rc.d = bytes(data)
        rc._proc_sigs = rc.proc_signatures()
        with self.assertRaisesRegex(Refused, "not exactly one internal procedure"):
            rc._run(pos, 7)

    def test_run_rejects_input_and_output_root_type_mismatches(self):
        rc, pos = self.run_fixture(root_type=3)  # LOGICAL node, INTEGER descriptor/signature.
        with self.assertRaisesRegex(Refused, "expression type 3 != descriptor type 4"):
            rc._run(pos, 7)

    def test_run_rejects_integer_root_with_logical_constant_payload(self):
        rc, pos = self.run_fixture(root_type=4)
        data = bytearray(rc.d)
        data[rc.pool + 0x60 + 19] = 3
        rc.d = bytes(data)
        with self.assertRaisesRegex(Refused, "constant root type 4 != payload type 3"):
            rc._run(pos, 7)

    def test_run_rejects_reference_type_mismatch_for_all_argument_modes(self):
        for mode in (1, 2, 4):
            signature = b"PROC Target ,,1 p 4 0" if mode == 1 else (
                b"PROC Target ,,2 p 4 0" if mode == 2 else b"PROC Target ,,3 p 4 0")
            rc, pos = self.run_fixture(signature=signature, mode=mode, target_type=4, root_type=4)
            data = bytearray(rc.d); o = rc.pool + 0x60
            data[o + 2] = 0x22; put(data, o + 16, "HHH", 0, 2, 4)
            if mode == 1:
                rc._frame = 0; rc._names = {2: "logical_param"}
                rc._param_types = {2: 3}; rc._locals = {}
            else:
                rc._param_types[(0, 2)] = 3
            rc.d = bytes(data)
            with self.subTest(mode=mode), self.assertRaisesRegex(Refused, "reference payload type 4 != declared type 3"):
                rc._run(pos, 7)

    def test_constant_root_payload_types_and_decimal_promotion(self):
        for root_type, payload_type, accepted in ((4, 3, False), (4, 4, True), (5, 4, True)):
            rc = self.decoder()
            data = bytearray(rc.d)
            o = rc.pool + 8
            put(data, o, "BB", root_type, 0); data[o + 2] = 0x25
            put(data, o + 6, "H", 32); data[o + 19] = payload_type
            put(data, o + 22, "H", 0); put(data, o + 24, "q", 5)
            rc.d = bytes(data)
            if accepted:
                self.assertEqual("5", rc.expr(o, {}))
            else:
                with self.assertRaisesRegex(Refused, "constant root type 4 != payload type 3"):
                    rc.expr(o, {})

    def test_reference_root_payload_types_and_decimal_promotion(self):
        for root_type, payload_type, accepted in ((4, 3, False), (5, 4, True)):
            rc = self.decoder()
            data = bytearray(rc.d)
            o = rc.pool + 8
            put(data, o, "BB", root_type, 0); data[o + 2] = 0x22
            put(data, o + 6, "H", 24); put(data, o + 16, "HHH", 0, 2, payload_type)
            rc.d = bytes(data); rc._frame = 0; rc._names = {2: "v"}
            if accepted:
                self.assertEqual("v", rc.expr(o, rc._names))
            else:
                with self.assertRaisesRegex(Refused, "reference root type 4 != payload type 3"):
                    rc.expr(o, rc._names)

    def test_reference_payload_must_match_declared_parameter_type(self):
        rc = self.decoder()
        data = bytearray(rc.d)
        o = rc.pool + 8
        put(data, o, "BB", 4, 0); data[o + 2] = 0x22
        put(data, o + 6, "H", 24); put(data, o + 16, "HHH", 0, 2, 4)
        rc.d = bytes(data); rc._frame = 0; rc._names = {2: "logical_param"}
        rc._param_types = {2: 3}; rc._locals = {}
        with self.assertRaisesRegex(Refused, "reference payload type 4 != declared type 3"):
            rc.expr(o, rc._names)

    def test_expression_type_inference_checks_not_and_return_value(self):
        rc = self.decoder()
        data = bytearray(rc.d)
        o, child = rc.pool + 8, rc.pool + 24
        put(data, o, "BB", 4, 1); data[o + 2] = 0x13
        put(data, o + 6, "H", 48); put(data, o + 8, "H", child - o)
        put(data, child, "BB", 3, 0); data[child + 2] = 0x25
        put(data, child + 6, "H", 32); data[child + 19] = 3
        put(data, child + 22, "H", 0); data[child + 24] = 1
        rc.d = bytes(data)
        with self.assertRaisesRegex(Refused, "expression result type 4 != inferred type 3"):
            rc.expr(o, {})
        rc = self.decoder(); data = bytearray(rc.d); o = rc.pool + 8
        put(data, o, "BB", 4, 0); data[o + 2] = 0xC3; put(data, o + 6, "H", 8)
        rc.d = bytes(data)
        with self.assertRaisesRegex(Refused, "expression result type 4 != inferred type 1"):
            rc.expr(o, {})

    def test_unknown_constant_checks_type_before_question_value_return(self):
        for root_type, payload_type, accepted in ((4, 3, False), (5, 4, True), (4, 4, True)):
            rc = self.decoder(); data = bytearray(rc.d); o = rc.pool + 8
            put(data, o, "BB", root_type, 0); data[o + 2] = 0x25
            put(data, o + 6, "H", 24); data[o + 19] = payload_type
            put(data, o + 22, "H", 2); rc.d = bytes(data)
            if accepted:
                self.assertEqual("?", rc.expr(o, {}))
            else:
                with self.assertRaisesRegex(Refused, "constant root type 4 != payload type 3"):
                    rc.expr(o, {})

    def test_date_integer_arithmetic_types_from_preflight(self):
        for op, expected in ((0x00, 2), (0x01, 2)):
            rc = self.decoder(); data = bytearray(rc.d); parent = rc.pool + 8
            date, integer = rc.pool + 24, rc.pool + 48
            put(data, parent, "BB", expected, 2); data[parent + 2] = op
            put(data, parent + 6, "H", 64); put(data, parent + 8, "HH", date-parent, integer-parent)
            for off, slot, dtype in ((date, 2, 2), (integer, 3, 4)):
                put(data, off, "BB", dtype, 0); data[off + 2] = 0x22
                put(data, off + 6, "H", 24); put(data, off + 16, "HHH", 0, slot, dtype)
            rc.d = bytes(data); rc._frame = 0; rc._names = {2: "d", 3: "i"}
            rc._param_types = {2: 2, 3: 4}; rc._locals = {}
            self.assertEqual("(d + i)" if op == 0 else "(d - i)", rc.expr(parent, rc._names))
        rc, pos = self.run_fixture(signature=b"PROC Target ,,2 p 4 0", mode=2,
                                   target_type=3, root_type=3)
        with self.assertRaisesRegex(Refused, "expression type 3 != descriptor type 4"):
            rc._run(pos, 7)

    def test_run_arity_mode_type_and_extent_mismatches_refused(self):
        # Missing argument link and invalid mode/type descriptor.
        for rc, pos in (
            self.run_fixture(signature=b"PROC Target ,,1 p 4 0", corrupt=lambda d,p,a,q,b: put(d,p+0x10,"I",0)),
            self.run_fixture(mode=3),
            self.run_fixture(dtype=7),
            self.run_fixture(signature=b"PROC Target ,,1 p 4 1"),
            self.run_fixture(signature=b"PROC Target ,,2 p 4 0"),
            self.run_fixture(signature=b"PROC Target ,"),
        ):
            with self.assertRaises(Refused):
                rc._run(pos, 7)

    def test_run_link_into_command_refused(self):
        rc, pos = self.run_fixture()
        data = bytearray(rc.d)
        put(data, pos + 0x50 + 0x28 + 20, "I", 0x40)
        rc.d = bytes(data)
        with self.assertRaisesRegex(Refused, "link points inside"):
            rc._run(pos, 7)

    def test_return_value_opcode(self):
        rc = self.decoder()
        rc.d = bytearray(rc.d)
        rc.pool = 0x300; rc.sB = 0x100
        o = rc.pool + 8
        rc.d[o:o+8] = bytes((1, 0, 0xC3, 0, 0, 0, 8, 0))
        rc.d = bytes(rc.d)
        self.assertEqual("RETURN-VALUE", rc.expr(o, {}))

    def test_string_root_type_matches_character(self):
        for root_type, refused in ((1, False), (4, True)):
            rc = self.decoder()
            data = bytearray(rc.d)
            data[0x80:0x84] = b"TXS\0"
            o = rc.pool + 8
            put(data, o, "BB", root_type, 0); data[o + 2] = 0x98
            put(data, o + 6, "H", 24); put(data, o + 16, "II", 4, 0)
            rc.d = bytes(data); rc.txs = 0x80
            if refused:
                with self.assertRaisesRegex(Refused, "string result type 4 != CHARACTER type 1"):
                    rc.expr(o, {})
            else:
                self.assertEqual('""', rc.expr(o, {}))

    def test_call_root_type_matches_callee_return(self):
        for root_type, refused in ((4, False), (3, True)):
            rc = self.decoder()
            data = bytearray(rc.d)
            o = rc.pool + 8
            put(data, o, "BB", root_type, 3); data[o + 2] = 0xED
            put(data, o + 6, "H", 0x20); put(data, o + 16, "II", 0, 0)
            rc.d = bytes(data); rc.callees = ["F"]; rc._callee_rets = {"F": 4}
            if refused:
                with self.assertRaisesRegex(Refused, "call result type 3 != signature type 4"):
                    rc.expr(o, {})
            else:
                self.assertEqual("F()", rc.expr(o, {}))

    def test_procedure_without_areas_has_no_variable_references(self):
        rc = self.decoder()
        rc.d = bytes(0x600)
        rc.stmt_base = 0x100
        rc._rec_frames = (None, None)
        self.assertEqual({}, rc._proc_areas(0, (0, 0), [], {"params": []}, "P"))
        rc._frames = {}
        rc._proc = True
        rc._fname = "P"
        with self.assertRaises(Refused):
            rc._fk(3, 2, "reference outside procedure frame")


if __name__ == "__main__":
    unittest.main()
