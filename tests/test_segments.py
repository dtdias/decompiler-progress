from pathlib import Path
import struct
import tempfile
import unittest
try:
    from reference_corpus import requires_reference
except ImportError:  # imported as tests.<module>
    from tests.reference_corpus import requires_reference

from progress_decompiler.binary_reader import BinaryBoundsError
from progress_decompiler.segments import (
    FixedSegmentTable,
    RCodeHeader,
    SegmentRecord,
    SegmentMap,
    extract_segments,
    parse_segments_from_bytes,
    RCODE_MAGIC,
    segment_byte_evidence,
    segment_layout_summary,
    verified_segment_ranges,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _write_exact(data: bytearray, start: int, end: int, payload: bytes) -> None:
    if len(payload) != end - start:
        raise AssertionError(f"fixture payload length mismatch: {start}:{end}")
    data[start:end] = payload


class SegmentParserTests(unittest.TestCase):
    @staticmethod
    def _r_code_with_directory() -> bytearray:
        data = bytearray(160)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 64)
        return data

    def test_rejects_truncated_input(self) -> None:
        with self.assertRaises(ValueError) as error:
            parse_segments_from_bytes(b"short")
        self.assertIn("too small", str(error.exception))

    def test_rejects_invalid_magic(self) -> None:
        with self.assertRaises(ValueError) as error:
            parse_segments_from_bytes(b"X" * 128)
        self.assertIn("Unrecognized R-code magic", str(error.exception))

    def test_ignores_fixed_table_with_out_of_bounds_range(self) -> None:
        data = self._r_code_with_directory()
        struct.pack_into("<8I", data, 64, 100, 120, 140, 0, 20, 41, 21, 0)

        result = parse_segments_from_bytes(bytes(data))

        self.assertIsNone(result.fixed_table)
        self.assertEqual(
            ("fixed_segment_header_v1 rejected: range outside file",),
            result.diagnostics,
        )

    def test_ignores_directory_entry_with_out_of_bounds_range(self) -> None:
        data = self._r_code_with_directory()
        struct.pack_into("<3I", data, 64, 1, 140, 21)

        result = parse_segments_from_bytes(bytes(data))

        self.assertEqual((), result.segments)

    @requires_reference("matador.r")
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

    @requires_reference("matador.r")
    def test_all_referencias_corpus_files_parse_cleanly(self) -> None:
        corpus_files = list((REPO_ROOT / "referencias").rglob("*.r"))
        self.assertGreaterEqual(len(corpus_files), 12)

        for r_code in corpus_files:
            seg_map = extract_segments(r_code)
            self.assertEqual(1200, seg_map.header.version)
            self.assertGreater(seg_map.total_file_size, 0)
            self.assertIsNotNone(seg_map.text_segment)
            self.assertEqual("metadata", seg_map.result_class)
            self.assertEqual((), seg_map.diagnostics)

            if seg_map.fixed_table is not None:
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
                self.assertLessEqual(
                    fixed.debug_segment_offset + fixed.debug_segment_size,
                    seg_map.total_file_size,
                )
                self.assertLessEqual(
                    fixed.init_segment_offset + fixed.init_segment_size,
                    seg_map.total_file_size,
                )
                self.assertIsNotNone(fixed.table_offset)
                self.assertGreaterEqual(fixed.table_offset, 0)
            else:
                self.assertEqual("TXS", seg_map.text_segment.marker)
            self.assertTrue(
                all(
                    len(segment.source_field_offsets) == 3
                    and all(
                        0 <= source_offset + 4 <= seg_map.total_file_size
                        for source_offset in segment.source_field_offsets
                    )
                    for segment in seg_map.segments
                )
            )

    @requires_reference("matador.r")
    def test_rejects_oversized_file(self) -> None:
        matador_path = REPO_ROOT / "referencias" / "matador.r"
        with self.assertRaises(BinaryBoundsError):
            extract_segments(matador_path, max_file_bytes=100)

    @requires_reference("matador.r")
    def test_segment_byte_evidence_hashes_verified_ranges(self) -> None:
        evidence = segment_byte_evidence((REPO_ROOT / "referencias" / "matador.r").read_bytes())

        self.assertEqual("observed", evidence["status"])
        self.assertGreater(len(evidence["ranges"]), 10)
        self.assertTrue(all(item["sha256"] for item in evidence["ranges"]))
        self.assertTrue(all(item["source_field_offsets"] for item in evidence["ranges"]))
        self.assertTrue(all(item["end_exclusive"] <= evidence["total_file_size"] for item in evidence["ranges"]))

    def test_rejects_heuristic_directory_without_fixed_table(self) -> None:
        data = bytearray(160)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 64)
        struct.pack_into("<3I", data, 64, 1, 96, 32)

        evidence = segment_byte_evidence(bytes(data))

        self.assertEqual("unavailable", evidence["status"])
        self.assertEqual("verified fixed segment table is absent", evidence["reason"])
        self.assertEqual([], evidence["ranges"])

    def test_layout_summary_keeps_pre_directory_candidate_diagnostic(self) -> None:
        data = bytearray(256)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 64)
        struct.pack_into("<8I", data, 60, 128, 144, 160, 128, 16, 16, 16, 0)
        _write_exact(data, 128, 144, b"TXS\x00TEXT-SEGMENT")

        summary = segment_layout_summary(bytes(data))

        self.assertEqual("fixed_table_absent", summary["status"])
        self.assertIsNotNone(summary["pre_directory_fixed_table_candidate"])
        self.assertIn("diagnostic_only", summary["candidate_policy"])

    def test_admits_fixed_table_after_record_nul_padding(self) -> None:
        data = bytearray(512)
        data[:4] = RCODE_MAGIC
        data[96:105] = b"MAIN main"
        struct.pack_into("<8I", data, 128, 256, 272, 288, 256, 16, 16, 16, 0)
        _write_exact(data, 256, 272, b"TXS\x00TEXT-SEGMENT")

        result = parse_segments_from_bytes(bytes(data))

        self.assertIsNotNone(result.fixed_table)
        self.assertEqual("fixed_segment_header_after_record_padding_v1", result.fixed_table.rule)
        self.assertEqual(128, result.fixed_table.table_offset)
        self.assertEqual(128, result.segment_directory_offset)

    def test_admits_unique_fixed_table_after_ext_records(self) -> None:
        data = bytearray(512)
        data[:4] = RCODE_MAGIC
        data[96:105] = b"MAIN main"
        ext_record = b"EXT GetLastError 0,4 0,\x00"
        _write_exact(data, 128, 128 + len(ext_record), ext_record)
        struct.pack_into("<8I", data, 192, 256, 272, 288, 256, 16, 16, 16, 0)
        struct.pack_into("<3I", data, 224, 1, 320, 16)
        _write_exact(data, 256, 272, b"TXS\x00TEXT-SEGMENT")
        _write_exact(data, 320, 336, b"ACTION-SEGMENT-0")

        result = parse_segments_from_bytes(bytes(data))

        self.assertIsNotNone(result.fixed_table)
        self.assertEqual("fixed_segment_header_after_ext_records_v1", result.fixed_table.rule)
        self.assertEqual(192, result.fixed_table.table_offset)
        self.assertEqual([(1, 320, 16)], [(item.segment_id, item.offset, item.size) for item in result.segments])

    def test_rejects_ambiguous_fixed_tables_after_ext_records(self) -> None:
        data = bytearray(768)
        data[:4] = RCODE_MAGIC
        data[96:105] = b"MAIN main"
        ext_record = b"EXT GetLastError 0,4 0,\x00"
        _write_exact(data, 128, 128 + len(ext_record), ext_record)
        struct.pack_into("<8I", data, 192, 384, 400, 416, 384, 16, 16, 16, 0)
        struct.pack_into("<3I", data, 224, 1, 512, 16)
        struct.pack_into("<8I", data, 256, 448, 464, 480, 448, 16, 16, 16, 0)
        struct.pack_into("<3I", data, 288, 2, 544, 16)

        result = parse_segments_from_bytes(bytes(data))

        self.assertIsNone(result.fixed_table)
        self.assertIn(
            "fixed_segment_header_after_ext_records_v1 is ambiguous",
            result.diagnostics,
        )

    def test_counts_consecutive_ext_records(self) -> None:
        data = bytearray(256)
        data[:4] = RCODE_MAGIC
        ext_records = b"EXT First 0,4 0,\x00EXT Second 0,4 0,\x00"
        _write_exact(data, 96, 96 + len(ext_records), ext_records)

        summary = segment_layout_summary(bytes(data))

        self.assertEqual(2, summary["ext_record_count"])

    def test_rejects_zero_count_compact_table_after_ext_records(self) -> None:
        data = bytearray(512)
        data[:4] = RCODE_MAGIC
        ext_record = b"EXT Probe 0,4 0,\x00"
        _write_exact(data, 96, 96 + len(ext_record), ext_record)
        struct.pack_into("<8I", data, 192, 256, 272, 0, 256, 16, 16, 0, 0)
        _write_exact(data, 256, 272, b"TXS\x00TEXT-SEGMENT")

        result = parse_segments_from_bytes(bytes(data))
        evidence = segment_byte_evidence(bytes(data))

        self.assertIsNone(result.fixed_table)
        self.assertTrue(
            any("post-EXT fallback requires validated directory" in diagnostic for diagnostic in result.diagnostics)
        )
        self.assertEqual("unavailable", evidence["status"])

    def test_ignores_embedded_ext_text(self) -> None:
        data = bytearray(160)
        data[:4] = RCODE_MAGIC
        embedded = b"XEXT Embedded 0,4 0,\x00"
        _write_exact(data, 96, 96 + len(embedded), embedded)

        summary = segment_layout_summary(bytes(data))

        self.assertEqual(0, summary["ext_record_count"])

    def test_parses_compact_min_size_fixed_table(self) -> None:
        data = bytearray(224)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 24)
        struct.pack_into("<8I", data, 112, 160, 176, 0, 160, 16, 16, 0, 1)
        struct.pack_into("<3I", data, 144, 1, 192, 16)
        _write_exact(data, 160, 176, b"TEXT-SEGMENT-000")
        _write_exact(data, 176, 192, b"DEBUG-SEGMENT-00")
        _write_exact(data, 192, 208, b"ACTION-SEGMENT-0")

        segment_map = parse_segments_from_bytes(bytes(data))
        evidence = segment_byte_evidence(bytes(data))

        self.assertEqual(112, segment_map.segment_directory_offset)
        self.assertEqual("compact_min_size_segment_header_v1", segment_map.fixed_table.rule)
        self.assertEqual(112, segment_map.fixed_table.table_offset)
        self.assertEqual(0, segment_map.fixed_table.init_segment_offset)
        self.assertEqual([(1, 192, 16)], [(item.segment_id, item.offset, item.size) for item in segment_map.segments])
        self.assertEqual((144, 148, 152), segment_map.segments[0].source_field_offsets)
        ranges = {item.range_id: item for item in verified_segment_ranges(segment_map)}
        self.assertEqual((112, 128), ranges["fixed:text"].source_field_offsets)
        self.assertEqual((116, 132), ranges["fixed:debug"].source_field_offsets)
        self.assertEqual((144, 148, 152), ranges["directory:1"].source_field_offsets)
        self.assertEqual("observed", evidence["status"])
        self.assertEqual(
            {"fixed:text", "fixed:debug", "directory:1"},
            {item["range_id"] for item in evidence["ranges"]},
        )

    def test_rejects_compact_table_without_marker(self) -> None:
        data = bytearray(224)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 112)
        struct.pack_into("<8I", data, 112, 160, 176, 0, 0, 16, 16, 0, 1)
        struct.pack_into("<3I", data, 144, 1, 192, 16)

        result = parse_segments_from_bytes(bytes(data))
        evidence = segment_byte_evidence(bytes(data))

        self.assertIsNone(result.fixed_table)
        self.assertTrue(any("compact_min_size_segment_header_v1 rejected" in item for item in result.diagnostics))
        self.assertEqual("unavailable", evidence["status"])

    def test_rejects_ambiguous_compact_scan_candidates(self) -> None:
        data = bytearray(512)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<8I", data, 112, 400, 416, 0, 400, 16, 16, 0, 1)
        struct.pack_into("<3I", data, 144, 1, 448, 16)
        struct.pack_into("<8I", data, 240, 320, 336, 0, 320, 16, 16, 0, 1)
        struct.pack_into("<3I", data, 272, 2, 464, 16)

        result = parse_segments_from_bytes(bytes(data))

        self.assertIsNone(result.fixed_table)
        self.assertEqual((), result.segments)
        self.assertEqual(
            ("compact_min_size_segment_header_v1 is ambiguous",),
            result.diagnostics,
        )

    def test_explicit_compact_table_precedes_scan_candidates(self) -> None:
        data = bytearray(512)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 112)
        struct.pack_into("<8I", data, 112, 400, 416, 0, 400, 16, 16, 0, 1)
        struct.pack_into("<3I", data, 144, 1, 448, 16)
        struct.pack_into("<8I", data, 240, 320, 336, 0, 320, 16, 16, 0, 1)
        struct.pack_into("<3I", data, 272, 2, 464, 16)

        result = parse_segments_from_bytes(bytes(data))

        self.assertEqual(112, result.segment_directory_offset)
        self.assertEqual(112, result.fixed_table.table_offset)
        self.assertEqual([(1, 448, 16)], [
            (item.segment_id, item.offset, item.size) for item in result.segments
        ])

    def test_rejects_truncated_compact_directory(self) -> None:
        data = bytearray(224)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 112)
        struct.pack_into("<8I", data, 112, 160, 176, 0, 160, 16, 16, 0, 2)
        struct.pack_into("<3I", data, 144, 1, 192, 16)

        result = parse_segments_from_bytes(bytes(data))

        self.assertIsNone(result.fixed_table)
        self.assertTrue(any("directory incomplete" in item for item in result.diagnostics))

    def test_rejects_compact_directory_overlapping_fixed_range(self) -> None:
        data = bytearray(224)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 112)
        struct.pack_into("<8I", data, 112, 160, 176, 0, 160, 16, 16, 0, 1)
        struct.pack_into("<3I", data, 144, 1, 176, 16)

        result = parse_segments_from_bytes(bytes(data))

        self.assertIsNone(result.fixed_table)
        self.assertTrue(any("directory incomplete" in item for item in result.diagnostics))

    def test_rejects_compact_directory_duplicate_id(self) -> None:
        data = bytearray(256)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 112)
        struct.pack_into("<8I", data, 112, 176, 192, 0, 176, 16, 16, 0, 2)
        struct.pack_into("<3I", data, 144, 1, 224, 16)
        struct.pack_into("<3I", data, 156, 1, 240, 16)

        result = parse_segments_from_bytes(bytes(data))

        self.assertIsNone(result.fixed_table)
        self.assertEqual(
            ("compact_min_size_segment_header_v1 rejected: directory incomplete or overlapping",),
            result.diagnostics,
        )

    def test_rejects_compact_directory_overlapping_entries(self) -> None:
        data = bytearray(256)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 112)
        struct.pack_into("<8I", data, 112, 176, 192, 0, 176, 16, 16, 0, 2)
        struct.pack_into("<3I", data, 144, 1, 224, 32)
        struct.pack_into("<3I", data, 156, 2, 240, 16)

        result = parse_segments_from_bytes(bytes(data))

        self.assertIsNone(result.fixed_table)
        self.assertEqual(
            ("compact_min_size_segment_header_v1 rejected: directory incomplete or overlapping",),
            result.diagnostics,
        )

    def test_compact_directory_scanner_consumes_declared_count_only(self) -> None:
        data = bytearray(256)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 24)
        struct.pack_into("<8I", data, 112, 160, 176, 0, 160, 16, 16, 0, 1)
        struct.pack_into("<3I", data, 144, 1, 192, 16)
        struct.pack_into("<3I", data, 156, 2, 208, 16)

        result = parse_segments_from_bytes(bytes(data))

        self.assertEqual([(1, 192, 16)], [(item.segment_id, item.offset, item.size) for item in result.segments])

    def test_compact_directory_direct_path_consumes_declared_count_only(self) -> None:
        data = bytearray(256)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 112)
        struct.pack_into("<8I", data, 112, 160, 176, 0, 160, 16, 16, 0, 1)
        struct.pack_into("<3I", data, 144, 1, 192, 16)
        struct.pack_into("<3I", data, 156, 2, 208, 16)

        result = parse_segments_from_bytes(bytes(data))

        self.assertEqual(112, result.segment_directory_offset)
        self.assertEqual([(1, 192, 16)], [(item.segment_id, item.offset, item.size) for item in result.segments])

    def test_rejects_legacy_directory_entry_overlapping_fixed_ranges(self) -> None:
        for segment_offset in (160, 176, 192, 112):
            with self.subTest(segment_offset=segment_offset):
                data = bytearray(320)
                data[:4] = RCODE_MAGIC
                struct.pack_into("<I", data, 0x38, 112)
                struct.pack_into("<8I", data, 112, 160, 176, 192, 160, 16, 16, 16, 0)
                struct.pack_into("<3I", data, 144, 1, segment_offset, 16)

                result = parse_segments_from_bytes(bytes(data))

                self.assertEqual((), result.segments)
                self.assertEqual(
                    ("segment_directory_entry_v1 rejected at offset 144: payload overlaps fixed range",),
                    result.diagnostics,
                )

    def test_accepts_legacy_duplicate_id_with_distinct_ranges(self) -> None:
        data = bytearray(320)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 112)
        struct.pack_into("<8I", data, 112, 160, 176, 192, 160, 16, 16, 16, 0)
        struct.pack_into("<3I", data, 144, 1, 240, 16)
        struct.pack_into("<3I", data, 156, 1, 256, 16)

        result = parse_segments_from_bytes(bytes(data))

        self.assertEqual([(1, 240, 16), (1, 256, 16)], [
            (item.segment_id, item.offset, item.size) for item in result.segments
        ])
        ranges = verified_segment_ranges(result)
        self.assertEqual(
            ["directory:1:1", "directory:1:2"],
            [item.range_id for item in ranges if item.source == "segment_directory"],
        )

    def test_rejects_legacy_overlapping_entry(self) -> None:
        data = bytearray(320)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 112)
        struct.pack_into("<8I", data, 112, 160, 176, 192, 160, 16, 16, 16, 0)
        struct.pack_into("<3I", data, 144, 1, 240, 32)
        struct.pack_into("<3I", data, 156, 2, 256, 16)

        result = parse_segments_from_bytes(bytes(data))

        self.assertEqual([(1, 240, 32)], [
            (item.segment_id, item.offset, item.size) for item in result.segments
        ])
        self.assertEqual(
            ("segment_directory_entry_v1 rejected at offset 156: payload overlaps admitted segment range",),
            result.diagnostics,
        )

    def test_rejects_compact_directory_count_zero(self) -> None:
        data = bytearray(224)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 112)
        struct.pack_into("<8I", data, 112, 160, 176, 0, 160, 16, 16, 0, 0)

        result = parse_segments_from_bytes(bytes(data))
        evidence = segment_byte_evidence(bytes(data))

        self.assertIsNone(result.fixed_table)
        self.assertEqual(
            ("compact_min_size_segment_header_v1 rejected: directory incomplete or overlapping",),
            result.diagnostics,
        )
        self.assertEqual("unavailable", evidence["status"])

    def test_accepts_compact_directory_count_64(self) -> None:
        data = bytearray(2176)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 112)
        struct.pack_into("<8I", data, 112, 1024, 1040, 0, 1024, 16, 16, 0, 64)
        for index in range(64):
            struct.pack_into("<3I", data, 144 + index * 12, index + 1, 1088 + index * 16, 16)

        result = parse_segments_from_bytes(bytes(data))

        self.assertIsNotNone(result.fixed_table)
        self.assertEqual(64, len(result.segments))
        self.assertEqual(64, result.segments[-1].segment_id)

    def test_rejects_compact_directory_count_above_bound(self) -> None:
        data = bytearray(224)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 112)
        struct.pack_into("<8I", data, 112, 160, 176, 0, 160, 16, 16, 0, 65)

        result = parse_segments_from_bytes(bytes(data))

        self.assertIsNone(result.fixed_table)
        self.assertEqual(
            ("compact_min_size_segment_header_v1 rejected: directory incomplete or overlapping",),
            result.diagnostics,
        )

    def test_rejects_physically_truncated_compact_directory(self) -> None:
        data = bytearray(160)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 112)
        struct.pack_into("<8I", data, 112, 80, 96, 0, 80, 16, 16, 0, 2)
        struct.pack_into("<3I", data, 144, 1, 156, 4)

        result = parse_segments_from_bytes(bytes(data))

        self.assertIsNone(result.fixed_table)
        self.assertEqual(
            ("compact_min_size_segment_header_v1 rejected: directory incomplete or overlapping",),
            result.diagnostics,
        )

    def test_accepts_compact_payload_ending_at_eof(self) -> None:
        data = bytearray(224)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 112)
        struct.pack_into("<8I", data, 112, 160, 176, 0, 160, 16, 16, 0, 1)
        struct.pack_into("<3I", data, 144, 1, 208, 16)

        evidence = segment_byte_evidence(bytes(data))

        self.assertEqual("observed", evidence["status"])
        self.assertEqual({"fixed:text", "fixed:debug", "directory:1"}, {
            item["range_id"] for item in evidence["ranges"]
        })

    def test_rejects_compact_payload_past_eof(self) -> None:
        data = bytearray(224)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 112)
        struct.pack_into("<8I", data, 112, 160, 176, 0, 160, 16, 16, 0, 1)
        struct.pack_into("<3I", data, 144, 1, 208, 17)

        result = parse_segments_from_bytes(bytes(data))

        self.assertIsNone(result.fixed_table)
        self.assertEqual(
            ("compact_min_size_segment_header_v1 rejected: directory incomplete or overlapping",),
            result.diagnostics,
        )

    def test_compact_directory_can_extend_beyond_legacy_scan_window(self) -> None:
        data = bytearray(640)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 24)
        struct.pack_into("<8I", data, 480, 560, 576, 0, 560, 16, 16, 0, 2)
        struct.pack_into("<3I", data, 512, 1, 592, 16)
        struct.pack_into("<3I", data, 524, 2, 608, 16)

        result = parse_segments_from_bytes(bytes(data))

        self.assertEqual(480, result.segment_directory_offset)
        self.assertEqual([(1, 592, 16), (2, 608, 16)], [
            (item.segment_id, item.offset, item.size) for item in result.segments
        ])

    def test_rejects_ambiguous_overlapping_verified_ranges(self) -> None:
        segment_map = SegmentMap(
            header=RCodeHeader("0x56ced309", 0, 0, 1200),
            segment_directory_offset=64,
            procedure_marker_count=0,
            segments=(
                SegmentRecord(1, 100, 20, "action_code", "test", "structural"),
            ),
            text_segment=None,
            fixed_table=FixedSegmentTable(110, 10, 120, 10, 130, 10),
            total_file_size=200,
        )

        with self.assertRaisesRegex(ValueError, "overlapping verified segment ranges"):
            verified_segment_ranges(segment_map)

