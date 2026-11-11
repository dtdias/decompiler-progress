import struct
import unittest

from progress_decompiler.header_research import decode_header_table
from progress_decompiler.segments import RCODE_MAGIC


def fixture(compact=False):
    data = bytearray(800)
    data[:4] = RCODE_MAGIC
    table = 112 if compact else 256
    struct.pack_into('<I', data, 0x38, table - 88)
    struct.pack_into('<I', data, 0x50, 700 if compact else 760)
    words = (456, 656, 0 if compact else 700, 456, 200, 24,
             0 if compact else 60, 1)
    struct.pack_into('<8I', data, table, *words)
    return data


class HeaderResearchTests(unittest.TestCase):
    def test_full_and_compact_are_hypotheses_with_full_partition(self):
        for compact in (False, True):
            with self.subTest(compact=compact):
                result = decode_header_table(bytes(fixture(compact)))
                self.assertEqual(result.table_offset, 112 if compact else 256)
                self.assertEqual(result.confidence, 'hypothesis')
                self.assertEqual(result.partition[0][0], 0)
                self.assertEqual(result.partition[-1][1], 800)
                self.assertTrue(all(a[1] == b[0] for a, b in zip(result.partition, result.partition[1:])))

    def test_rejects_truncated_and_bad_magic(self):
        for data in (b'', bytes(fixture())[:80], b'xxxx' + bytes(fixture())[4:]):
            with self.subTest(length=len(data)), self.assertRaises(ValueError):
                decode_header_table(data)

    def test_rejects_bad_table_and_invalid_sizes(self):
        for offset, value in ((0x38, 900), (256, 100), (268, 457),
                              (272, 201), (276, 500), (264, 670),
                              (280, 0), (0x50, 720)):
            data = fixture()
            struct.pack_into('<I', data, offset, value)
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                decode_header_table(bytes(data))


if __name__ == '__main__':
    unittest.main()
