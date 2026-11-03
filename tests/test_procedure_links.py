from pathlib import Path
import unittest

from progress_decompiler.procedure_links import link_procedure_records_to_code_ranges
from progress_decompiler.procedure_records import parse_proc_records
from progress_decompiler.segments import VerifiedSegmentRange


REPO_ROOT = Path(__file__).resolve().parents[1]


def _range(
    range_id: str,
    offset: int,
    size: int,
    *,
    kind: str = "procedure_segment_43",
) -> VerifiedSegmentRange:
    return VerifiedSegmentRange(
        range_id=range_id,
        offset=offset,
        size=size,
        kind=kind,
        source="segment_directory",
        rule="segment_directory_entry_v1",
        confidence="structural",
        source_field_offsets=(8, 12, 16),
    )


class ProcedureCodeLinkTests(unittest.TestCase):
    def test_unique_name_anchor_is_candidate_not_body_claim(self) -> None:
        data = b"\x00PROC Alpha 1,,\x00" + b"\x00" * 8 + b"Alpha\x00TAIL"
        links = link_procedure_records_to_code_ranges(
            parse_proc_records(data),
            data,
            (_range("directory:43", 24, 10),),
        )

        self.assertEqual(1, len(links))
        self.assertEqual("candidate", links[0].status)
        self.assertEqual("name_anchor", links[0].relation)
        self.assertEqual((24,), links[0].name_anchor_offsets)
        self.assertEqual("directory:43", links[0].candidate_ranges[0].range_id)
        self.assertIn("does not establish", links[0].diagnostics[0])

    def test_name_prefix_is_not_an_exact_anchor(self) -> None:
        data = b"\x00PROC Alpha 1,,\x00" + b"\x00" * 8 + b"AlphaExtra"
        links = link_procedure_records_to_code_ranges(
            parse_proc_records(data),
            data,
            (_range("directory:43", 24, 10),),
        )

        self.assertEqual("unresolved", links[0].status)
        self.assertEqual((), links[0].name_anchor_offsets)

    def test_name_anchor_cannot_cross_range_boundary(self) -> None:
        data = b"\x00PROC Alpha 1,,\x00Alpha"
        anchor = data.index(b"Alpha")
        links = link_procedure_records_to_code_ranges(
            parse_proc_records(data),
            data,
            (
                _range("directory:43:left", anchor, 2),
                _range("directory:43:right", anchor + 2, 3),
            ),
        )

        self.assertEqual("unresolved", links[0].status)
        self.assertEqual((), links[0].name_anchor_offsets)

    def test_record_span_inside_code_range_is_observed_metadata(self) -> None:
        data = b"\x00PROC Alpha 1,,\x00" + b"\x00" * 8
        links = link_procedure_records_to_code_ranges(
            parse_proc_records(data),
            data,
            (_range("directory:43", 0, 16),),
        )

        self.assertEqual("observed", links[0].status)
        self.assertEqual("record_span", links[0].relation)
        self.assertEqual((1, 15), (links[0].record_span_start, links[0].record_span_end))

    def test_repeated_anchor_is_ambiguous(self) -> None:
        data = b"\x00PROC Alpha 1,,\x00" + b"\x00" * 8 + b"Alpha.Alpha"
        links = link_procedure_records_to_code_ranges(
            parse_proc_records(data),
            data,
            (_range("directory:43", 24, 11),),
        )

        self.assertEqual("ambiguous", links[0].status)
        self.assertEqual((24, 30), links[0].name_anchor_offsets)

    def test_non_code_name_occurrence_does_not_link(self) -> None:
        data = b"\x00PROC Alpha 1,,\x00" + b"\x00" * 8 + b"Alpha"
        links = link_procedure_records_to_code_ranges(
            parse_proc_records(data),
            data,
            (_range("fixed:text", 24, 5, kind="text"),),
        )

        self.assertEqual("unresolved", links[0].status)
        self.assertEqual("none", links[0].relation)
        self.assertEqual((), links[0].candidate_ranges)

    def test_rejects_overlapping_or_out_of_bounds_ranges(self) -> None:
        data = b"\x00PROC Alpha 1,,\x00Alpha"
        records = parse_proc_records(data)
        with self.assertRaises(ValueError):
            link_procedure_records_to_code_ranges(
                records,
                data,
                (_range("a", 0, 10), _range("b", 5, 10)),
            )
        with self.assertRaises(ValueError):
            link_procedure_records_to_code_ranges(
                records,
                data,
                (_range("a", 0, len(data) + 1),),
            )
        with self.assertRaises(ValueError):
            link_procedure_records_to_code_ranges(
                records,
                data,
                (VerifiedSegmentRange(
                    range_id="a",
                    offset=0,
                    size=5,
                    kind="procedure_segment_43",
                    source="segment_directory",
                    rule="segment_directory_entry_v1",
                    confidence="structural",
                    source_field_offsets=(len(data),),
                ),),
            )

    def test_tampered_record_span_fails_closed(self) -> None:
        data = b"\x00PROC Alpha 1,,\x00" + b"\x00" * 8 + b"Alpha"
        record = parse_proc_records(data)[0]
        tampered = record.__class__(
            name=record.name,
            offset=record.offset,
            procedure_code=record.procedure_code,
            raw=record.raw,
            parameters=record.parameters,
            malformed_fields=record.malformed_fields,
            record_start=record.record_start,
            record_end=record.record_end,
            raw_hex="00",
            rule=record.rule,
            confidence=record.confidence,
        )

        link = link_procedure_records_to_code_ranges(
            (tampered,),
            data,
            (_range("directory:43", 24, 5),),
        )[0]

        self.assertEqual("candidate", link.status)
        self.assertTrue(any("stored raw hex" in item for item in link.diagnostics))


if __name__ == "__main__":
    unittest.main()
