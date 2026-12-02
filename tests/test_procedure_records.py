from pathlib import Path
import tempfile
import unittest
try:
    from reference_corpus import requires_reference
except ImportError:  # imported as tests.<module>
    from tests.reference_corpus import requires_reference

from progress_decompiler.procedure_records import (
    extract_proc_records,
    parse_proc_records,
    source_procedure_parameters,
)


REPO_ROOT = Path(__file__).resolve().parents[1]


class ProcedureRecordTests(unittest.TestCase):
    def test_parse_empty_and_parameterized_records_without_code_mapping(self) -> None:
        records = parse_proc_records(
            b"\x00PROC Empty 1,,\x00PROC Filled 1,,1 name 10 0,2 result 3 0\x00"
        )

        self.assertEqual(["Empty", "Filled"], [record.name for record in records])
        self.assertEqual((), records[0].parameters)
        self.assertEqual(["name", "result"], [item.name for item in records[1].parameters])
        self.assertEqual(["10", "3"], [item.type_code for item in records[1].parameters])
        self.assertEqual(["1", "2"], [item.direction_code for item in records[1].parameters])
        self.assertEqual(["0", "0"], [item.trailing_code for item in records[1].parameters])
        self.assertEqual(1, records[0].record_start)
        self.assertEqual(15, records[0].record_end)
        self.assertEqual(
            records[0].raw.encode("ascii").hex(),
            records[0].raw_hex,
        )

    def test_record_span_preserves_noncanonical_whitespace_bytes(self) -> None:
        data = b"\x00PROC\tAlpha\n1,,\x00"
        record = parse_proc_records(data)[0]

        self.assertEqual(1, record.record_start)
        self.assertEqual(len(data) - 1, record.record_end)
        self.assertEqual(data[record.record_start : record.record_end].hex(), record.raw_hex)

    def test_truncated_record_without_nul_terminator_is_not_parsed(self) -> None:
        self.assertEqual([], parse_proc_records(b"\x00PROC Truncated 1,,"))

    def test_malformed_field_is_preserved_and_not_inferred(self) -> None:
        records = parse_proc_records(b"\x00PROC Broken 1,,1 missing-fields\x00")

        self.assertEqual((), records[0].parameters)
        self.assertEqual(["1 missing-fields"], list(records[0].malformed_fields))

    @requires_reference("matador.r")
    def test_matador_has_twelve_records_and_nineteen_parameters(self) -> None:
        records = extract_proc_records(REPO_ROOT / "referencias" / "matador.r")

        self.assertEqual(12, len(records))
        self.assertEqual(19, sum(len(record.parameters) for record in records))
        self.assertTrue(all(record.rule == "proc_signature_record_v1" for record in records))

    @requires_reference("matador.r", "matador.w")
    def test_source_signature_oracle_extracts_matador_parameters(self) -> None:
        signatures = source_procedure_parameters(REPO_ROOT / "referencias" / "matador.w")

        self.assertEqual(9, len(signatures["mostrarpopup"]))
        self.assertEqual("OUTPUT", signatures["montartextomassa"][0]["direction"])
