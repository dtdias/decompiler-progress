import struct
import unittest

from progress_decompiler.function_frames_research import research_function_frames
from progress_decompiler.segments import RCODE_MAGIC


def fixture():
    data = bytearray(800)
    data[:4] = RCODE_MAGIC
    struct.pack_into('<I', data, 0x38, 256 - 88)
    struct.pack_into('<I', data, 0x50, 760)
    struct.pack_into('<8I', data, 256, 456, 656, 700, 456, 200, 24, 60, 1)
    return data


class FunctionFrameResearchTests(unittest.TestCase):
    def test_exact_template_tail_and_offsets(self):
        data = fixture()
        template = bytes.fromhex('040125000000200010000000000000000000040400000000') + struct.pack('<i', -7) + b'\0' * 4
        data[765:765 + 32] = template
        data[740:744] = b'TXS\0'
        data[720:725] = b'hello'
        result = research_function_frames(bytes(data))
        self.assertEqual([(x.offset, x.length) for x in result.template_candidates], [(765, 32)])
        self.assertEqual([x.offset for x in result.txs_nul_occurrences], [740])
        self.assertIn((720, b'hello'), [(x.offset, x.value) for x in result.ascii_strings])
        self.assertEqual([x[0] for x in result.regions], ['A', 'B', 'C', 'tail'])
        self.assertEqual(result.template_candidates[0].confidence, 'hypothesis')

    def test_rejects_truncated_and_ignores_false_prefix(self):
        with self.assertRaises(ValueError):
            research_function_frames(bytes(fixture())[:80])
        data = fixture()
        prefix = bytes.fromhex('040125000000200010000000000000000000040400000000')
        data[765:765 + 32] = prefix + b'\x01\0\0\0' + b'\x01\0\0\0'
        result = research_function_frames(bytes(data))
        self.assertEqual(result.template_candidates, ())

    def test_candidate_crossing_c_tail_boundary_is_observed(self):
        data = fixture()
        prefix = bytes.fromhex('040125000000200010000000000000000000040400000000')
        data[745:777] = prefix + struct.pack('<i', 7) + bytes(4)
        result = research_function_frames(bytes(data))
        self.assertEqual([item.offset for item in result.template_candidates], [745])


if __name__ == '__main__':
    unittest.main()
