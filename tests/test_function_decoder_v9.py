"""Synthetic unit coverage for v9 procedure-area and UNDO decoding."""
import unittest

from progress_decompiler.function_decoder import RCode, Refused, render


class ProcedureV9Tests(unittest.TestCase):
    def undo_decoder(self, payload):
        data = bytearray(256)
        data[16:20] = (80).to_bytes(4, "little")
        data[60:64] = len(payload).to_bytes(4, "little")
        data[77:77 + len(payload)] = payload
        rc = RCode.__new__(RCode)
        rc.d = bytes(data)
        rc._fname = "P"
        return rc

    def test_undo_list_truncated_item_and_overrun_are_refused(self):
        for payload in (b"\x03ab\x00", b"\x05abc\x00"):
            with self.subTest(payload=payload), self.assertRaises(Refused):
                self.undo_decoder(payload)._undo_values(0, 16)

    def test_undo_list_invalid_size_and_nonzero_terminator_are_refused(self):
        rc = self.undo_decoder(b"\x00")
        rc.d = bytearray(rc.d)
        rc.d[60:64] = (0).to_bytes(4, "little")
        rc.d = bytes(rc.d)
        with self.assertRaisesRegex(Refused, "list size"):
            rc._undo_values(0, 16)
        with self.assertRaisesRegex(Refused, "terminator"):
            self.undo_decoder(b"\x01x\x01")._undo_values(0, 16)

    def test_undo_fd_maps_unknown_and_integer_is_big_endian_signed(self):
        self.assertEqual([("?",)], self.undo_decoder(b"\xfd\x00")._undo_values(0, 16))
        rc = self.undo_decoder(b"\x02\xff\x7f\x00")
        self.assertEqual("-129", rc._undo_value((b"\xff\x7f",), 4))
        self.assertEqual("-1", rc._undo_value((b"\xff",), 4))

    def test_undo_logical_invalid_decimal_and_date_refused(self):
        rc = self.undo_decoder(b"\x00")
        with self.assertRaisesRegex(Refused, "LOGICAL"):
            rc._undo_value((b"\x02",), 3)
        for dtype in (2, 5):
            with self.subTest(dtype=dtype), self.assertRaisesRegex(Refused, "not supported"):
                rc._undo_value((b"\x01",), dtype)

    @staticmethod
    def record_rcode(areas=(1, 1), frames=(3, 4)):
        # Name record at offset 112; padded name ends at 120, six fields follow.
        data = bytearray(512)
        data[0x50:0x54] = (400).to_bytes(4, "little")
        data[104:108] = (160).to_bytes(4, "little")
        data[119] = 0
        data[120:122] = b"P\x00"
        at = 128
        fields = (0, 8, 0, 0, 20, 40)
        for i, value in enumerate(fields):
            data[at + i * 4:at + i * 4 + 4] = value.to_bytes(4, "little")
        data[at + 78:at + 80] = frames[0].to_bytes(2, "little")
        data[at + 80:at + 82] = frames[1].to_bytes(2, "little")
        data[at + 84:at + 86] = sum(areas).to_bytes(2, "little")
        return RCode(bytes(data))

    def test_procedure_record_rejects_area_count_and_equal_frames(self):
        rc = self.record_rcode()
        data = bytearray(rc.d); data[212:214] = (1).to_bytes(2, "little")
        rc.d = bytes(data)
        with self.assertRaisesRegex(Refused, "area count"):
            rc.proc_record("P")
        rc = self.record_rcode(frames=(3, 3))
        with self.assertRaisesRegex(Refused, "equal area frames"):
            rc.proc_record("P")

    def test_procedure_parameter_outside_areas_and_slot_over_area_refused(self):
        rc = RCode.__new__(RCode)
        rc.d = bytes(512)
        rc._rec_frames = (3, 4)
        sig = {"params": [{"name": "p", "mode": 1, "type": 4, "extent": 0}]}
        with self.assertRaisesRegex(Refused, "outside procedure areas"):
            rc._proc_areas(0, (0, 0), [(2, 5)], sig, "P")
        rc._rec_frames = (None, 4)
        rc.u32 = lambda o: 0 if o == 16 else (48 if o == 8 else 0)
        with self.assertRaisesRegex(Refused, "beyond area"):
            rc._proc_areas(0, (0, 32), [(5, 4)], sig, "P")

    def test_renderer_emits_initial_for_parameters_and_locals_in_both_areas(self):
        fn = {"kind": "PROCEDURE", "name": "P", "labels": set(),
              "params": [
                  {"name": "u", "mode": 2, "type": 4, "slot": 2, "frame": 3, "area": "u"},
                  {"name": "n", "mode": 1, "type": 1, "slot": 2, "frame": 4, "area": "n"}],
              "locals": {(3, 3): 4, (4, 3): 1}, "areas": {(3, 3): "u", (4, 3): "n"},
              "inits": {(3, 2): "7", (4, 2): '"x"', (3, 3): "8", (4, 3): '"y"'},
              "body": [("PRETURN", 1, None)]}
        text = render(fn)
        self.assertIn("PARAMETER u AS INTEGER INITIAL 7.", text)
        self.assertIn('PARAMETER n AS CHARACTER NO-UNDO INITIAL "x".', text)
        self.assertIn("VARIABLE lu3 AS INTEGER INITIAL 8.", text)
        self.assertIn('VARIABLE lv3 AS CHARACTER NO-UNDO INITIAL "y".', text)

    def test_undo_parameters_and_locals_render_without_no_undo(self):
        fn = {"kind": "PROCEDURE", "name": "P", "labels": set(),
              "params": [{"name": "p", "mode": 1, "type": 4, "slot": 2, "frame": 3, "area": "u"}],
              "locals": {(3, 3): 4}, "areas": {(3, 3): "u"}, "inits": {},
              "body": [("PRETURN", 1, None)]}
        text = render(fn)
        self.assertIn("PARAMETER p AS INTEGER.", text)
        self.assertIn("VARIABLE lu3 AS INTEGER.", text)
        self.assertNotIn("NO-UNDO", text)

    def test_pi_out_pi_chr_initial_parameter_render_regressions(self):
        for name, dtype, value, mode, expected in (
                ("pi_out", 4, "4", 2, "DEFINE OUTPUT PARAMETER r AS INTEGER INITIAL 4."),
                ("pi_chr", 1, '"x"', 2, 'DEFINE OUTPUT PARAMETER r AS CHARACTER INITIAL "x".')):
            fn = {"kind": "PROCEDURE", "name": name, "labels": set(),
                  "params": [{"name": "r", "mode": mode, "type": dtype, "slot": 2, "frame": 3, "area": "u"}],
                  "locals": {}, "areas": {}, "inits": {(3, 2): value},
                  "body": [("PRETURN", 1, None)]}
            with self.subTest(name=name):
                self.assertIn(expected, render(fn))


if __name__ == "__main__":
    unittest.main()
