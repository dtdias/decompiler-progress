import unittest
from unittest.mock import patch

from progress_decompiler.coverage_map import build_coverage_map
from progress_decompiler.segments import RCODE_MAGIC


class CoverageMapTests(unittest.TestCase):
    def sample(self):
        data = bytearray(160)
        data[:4] = RCODE_MAGIC
        data[0x38:0x3c] = (64).to_bytes(4, "little")
        data[64:96] = (100).to_bytes(4, "little") + (120).to_bytes(4, "little") + (140).to_bytes(4, "little") + bytes(4) + (20).to_bytes(4, "little") + (20).to_bytes(4, "little") + (10).to_bytes(4, "little") + bytes(4)
        return data

    def test_header_verified_ranges_remainder_and_volatility(self):
        first = self.sample()
        second = bytearray(first)
        second[110] ^= 1
        result = build_coverage_map([bytes(first), bytes(second)])
        self.assertEqual(160, result["total_file_size"])
        self.assertEqual("header", result["bytes"][0]["classification"])
        self.assertEqual("remainder", result["bytes"][8]["classification"])
        self.assertEqual("verified_range", result["bytes"][100]["classification"])
        self.assertTrue(result["bytes"][110]["volatile"])
        self.assertEqual("remainder", result["bytes"][150]["classification"])
        self.assertEqual(["fixed:text"], result["bytes"][100]["range_ids"])
        self.assertTrue(any(item["offset"] == 150 for item in result["uncovered"]))

    def test_rejects_empty_and_mismatched_repetitions(self):
        with self.assertRaises(ValueError):
            build_coverage_map([])
        with self.assertRaises(ValueError):
            build_coverage_map([bytes(self.sample()), b"x"])

    def test_rejects_different_range_maps(self):
        from types import SimpleNamespace

        first = (SimpleNamespace(range_id="fixed:text", offset=100, size=20),)
        second = (SimpleNamespace(range_id="fixed:text", offset=101, size=20),)
        sample = bytes(self.sample())
        with patch("progress_decompiler.coverage_map.verified_segment_ranges",
                   side_effect=[first, second]):
            with self.assertRaisesRegex(ValueError, "ranges differ"):
                build_coverage_map([sample, sample])


if __name__ == "__main__":
    unittest.main()
