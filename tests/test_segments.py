from pathlib import Path
import tempfile
import unittest

from progress_decompiler.binary_reader import BinaryBoundsError
from progress_decompiler.segments import (
    extract_segments,
    parse_segments_from_bytes,
    RCODE_MAGIC,
    SegmentMap,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


class SegmentParserTests(unittest.TestCase):
    def test_rejects_truncated_input(self) -> None:
        with self.assertRaises(ValueError) as error:
            parse_segments_from_bytes(b"short")
        self.assertIn("too small", str(error.exception))

    def test_rejects_invalid_magic(self) -> None:
        with self.assertRaises(ValueError) as error:
            parse_segments_from_bytes(b"X" * 128)
        self.assertIn("Unrecognized R-code magic", str(error.exception))

    def test_parses_matador_segments(self) -> None:
        matador_path = REPO_ROOT / "referencias" / "matador.r"
        res = extract_segments(matador_path)

        self.assertIsInstance(res, SegmentMap)
        self.assertEqual(1200, res.header.version)
        self.assertEqual("0x56ced309", res.header.magic_hex)
        self.assertGreater(res.segment_directory_offset, 0)
        self.assertGreaterEqual(len(res.segments), 10)
        self.assertIsNotNone(res.text_segment)
        self.assertEqual("TXS", res.text_segment.marker)
        self.assertGreater(res.text_segment.offset, 0)

        # Verify segments do not exceed file bounds
        for seg in res.segments:
            self.assertGreater(seg.offset, 0)
            self.assertGreater(seg.size, 0)
            self.assertLessEqual(seg.offset + seg.size, res.total_file_size)

    def test_all_referencias_corpus_files_parse_cleanly(self) -> None:
        corpus_files = list((REPO_ROOT / "referencias").rglob("*.r"))
        self.assertEqual(12, len(corpus_files))

        for r_code in corpus_files:
            seg_map = extract_segments(r_code)
            self.assertEqual(1200, seg_map.header.version)
            self.assertGreater(seg_map.total_file_size, 0)
            self.assertIsNotNone(seg_map.text_segment)
            self.assertEqual("metadata", seg_map.result_class)

            # Every reference binary must verify the contiguous fixed segment layout
            self.assertIsNotNone(seg_map.fixed_table)
            fixed = seg_map.fixed_table
            self.assertGreater(fixed.text_segment_offset, 0)
            self.assertGreater(fixed.text_segment_size, 0)
            self.assertEqual(
                fixed.text_segment_offset + fixed.text_segment_size,
                fixed.debug_segment_offset,
            )
            self.assertGreater(fixed.debug_segment_size, 0)
            self.assertGreater(fixed.init_segment_offset, 0)
            self.assertGreater(fixed.init_segment_size, 0)

    def test_rejects_oversized_file(self) -> None:
        matador_path = REPO_ROOT / "referencias" / "matador.r"
        with self.assertRaises(BinaryBoundsError):
            extract_segments(matador_path, max_file_bytes=100)

