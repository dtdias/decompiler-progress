"""Unit and opt-in OpenEdge coverage for the restricted function gate."""
from __future__ import annotations

import os
import re
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from progress_decompiler.function_gate import (
    build_harness,
    build_program_harness,
    classify_results,
    extract_oracle_function,
    extract_oracle_procedure,
    parse_harness_rows,
    parameter_vectors,
    rename_function_calls,
)
from progress_decompiler.openedge import OpenEdgeConfig


REPO_ROOT = Path(__file__).resolve().parents[1]


class BehaviourClassificationTests(unittest.TestCase):
    def test_equal_values_are_same(self):
        self.assertEqual("SAME", classify_results("42", "42"))

    def test_equal_errors_are_same_error(self):
        self.assertEqual("SAME-ERROR", classify_results("ERR:78", "ERR:78"))
        self.assertEqual("SAME-ERROR", classify_results("TIMEOUT", "TIMEOUT"))
        self.assertEqual("DIFF", classify_results("TIMEOUT", "42"))
        self.assertEqual("DIFF", classify_results("ERR:78", "ERR:79"))
        self.assertEqual("DIFF", classify_results("ERR:not-a-number", "ERR:not-a-number"))

    def test_different_values_and_error_value_are_diff(self):
        self.assertEqual("DIFF", classify_results("42", "43"))
        self.assertEqual("DIFF", classify_results("ERR:78", "42"))

    def test_normalized_messages_match_across_harness_prefixes(self):
        from progress_decompiler.function_gate import normalize_messages

        self.assertEqual(
            ["F returned 42 from <harness>"],
            normalize_messages(["Rec_F returned 42 from C:\\work\\harness.p"]),
        )
        self.assertEqual(
            ["F returned 42 from <harness>"],
            normalize_messages(["Ora_F returned 42 from C:\\work\\harness.p"]),
        )

    def test_normalize_messages_removes_line_label_and_only_harness_path(self):
        from progress_decompiler.function_gate import normalize_messages

        self.assertEqual(
            ["Line: failure at Line; unrelated text <harness>"],
            normalize_messages([
                "Line 9: failure at Line 9; unrelated text C:\\temp\\function-gate\\harness.p",
            ]),
        )

    def test_parse_messages_pairs_rec_and_ora_by_call_marker(self):
        from progress_decompiler.function_gate import parse_messages

        lines = [
            "CALL|F|0|REC", "Rec_F returned 42",
            "CALL|F|0|ORA", "Ora_F returned 42",
            "CALL|F|1|REC", "Rec_F returned 99",
            "CALL|F|1|ORA", "Ora_F returned 99",
        ]
        self.assertEqual(
            {(0, "REC"): ["Rec_F returned 42"], (0, "ORA"): ["Ora_F returned 42"],
             (1, "REC"): ["Rec_F returned 99"], (1, "ORA"): ["Ora_F returned 99"]},
            parse_messages(lines, "F", 2),
        )

    def test_parse_messages_rejects_missing_duplicate_or_out_of_order_markers(self):
        from progress_decompiler.function_gate import parse_messages

        for lines in (
            ["CALL|F|0|REC", "one"],
            ["CALL|F|0|REC", "one", "CALL|F|0|REC", "duplicate", "CALL|F|0|ORA"],
            ["CALL|F|0|ORA", "one", "CALL|F|0|REC", "two"],
        ):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                parse_messages(lines, "F", 1)

    def test_message_classification_detects_equal_and_different_diagnostics(self):
        self.assertEqual(
            "SAME", classify_results("42", "42", ["F returned 42"], ["F returned 42"])
        )
        self.assertEqual(
            "DIFF", classify_results("42", "42", ["REC error"], ["ORA error"])
        )

    def test_harness_rows_pair_each_vector_and_require_terminator(self):
        vectors = [("0",), ("1",)]
        rows = ["F\x010\x010\x010", "F\x011\x01ERR:78\x01ERR:78", "END-OF-HARNESS"]
        messages = {(i, side): [] for i in range(2) for side in ("REC", "ORA")}
        self.assertEqual(
            [
                {"arguments": ["0"], "status": "SAME", "value_rec": "0", "value_ora": "0", "messages_rec": [], "messages_ora": [], "messages_equal": False},
                {"arguments": ["1"], "status": "SAME-ERROR", "value_rec": "ERR:78", "value_ora": "ERR:78", "messages_rec": [], "messages_ora": [], "messages_equal": False},
            ],
            parse_harness_rows(rows, vectors, messages),
        )

    def test_harness_rows_reject_missing_terminator_and_invalid_extra_rows(self):
        vectors = [("0",)]
        messages = {(0, "REC"): [], (0, "ORA"): []}
        with self.assertRaises(ValueError):
            parse_harness_rows(["F\x010\x010\x010"], vectors, messages)
        with self.assertRaises(ValueError):
            parse_harness_rows(["F\x010\x010\x010", "END-OF-HARNESS", "unexpected"], vectors, messages)
        with self.assertRaises(ValueError):
            parse_harness_rows(["unhandled error", "F\x010\x010\x010", "END-OF-HARNESS"], vectors, messages)


class ParameterVectorTests(unittest.TestCase):
    def test_supported_parameter_types_have_deterministic_values(self):
        vectors = parameter_vectors(["INTEGER", "CHARACTER", "LOGICAL"])
        self.assertTrue(vectors)
        self.assertLessEqual(len(vectors), 96)
        self.assertTrue(all(len(vector) == 3 for vector in vectors))
        self.assertTrue(all(isinstance(value, str) for vector in vectors for value in vector))

    def test_vector_count_is_capped_at_64(self):
        self.assertEqual(96, len(parameter_vectors(["INTEGER"] * 8)))

    def test_large_vector_set_is_spaced_as_research(self):
        from itertools import product
        axis = [x[0] for x in parameter_vectors(["INTEGER"])]
        allc = list(product(axis, repeat=3))
        vectors = parameter_vectors(["INTEGER"] * 3)
        self.assertEqual(96, len(vectors))
        self.assertEqual([allc[(k * len(allc)) // 96] for k in range(96)], vectors)

    def test_single_parameter_vectors_include_required_values(self):
        self.assertEqual([(x,) for x in ("0", "1", "-1", "7", "255", "-30", "2147483647", "?", "2", "3", "4", "5", "6")], parameter_vectors(["INTEGER"]))
        self.assertEqual([(x,) for x in ('""', '"x"', '"  abc  "', '"?"', '" a b "', '"N/A"', "?", '"' + 'a' * 40 + '"', '"' + 'b c' * 40 + '"', '"' + 'z' * 260 + '"')], parameter_vectors(["CHARACTER"]))
        self.assertEqual([(x,) for x in ("TRUE", "FALSE", "?")], parameter_vectors(["LOGICAL"]))

    def test_decimal_and_date_vectors_are_deterministic(self):
        from progress_decompiler.function_gate import _parameter_types

        self.assertEqual([(x,) for x in ("0.0", "1.5", "-2.75", "1000.125", "?")], parameter_vectors(["DECIMAL"]))
        self.assertEqual([(x,) for x in ("1/1/2024", "2/29/2024", "12/31/1999", "?")], parameter_vectors(["DATE"]))
        self.assertEqual(["DECIMAL", "DATE"], _parameter_types("FUNCTION F RETURNS INTEGER (INPUT d AS DECIMAL, INPUT dt AS DATE): RETURN 1. END FUNCTION."))


class OracleExtractionTests(unittest.TestCase):
    def test_forward_and_main_are_not_part_of_definition(self):
        for header in ("FUNCTION f RETURNS INTEGER ():", "FUNCTION f RETURNS INTEGER:"):
            definition = header + " RETURN 1. END FUNCTION."
            source = "FUNCTION f RETURNS INTEGER () FORWARD.\nMESSAGE 'main'.\n" + definition
            with self.subTest(header=header):
                self.assertEqual(definition, extract_oracle_function(source, "f"))

    def test_extracts_name_case_insensitively(self):
        source = "FUNCTION colorbgr RETURNS INTEGER (): RETURN 1. END FUNCTION."
        result = extract_oracle_function(source, "ColorBGR")
        self.assertIsNotNone(result)
        self.assertIn("colorbgr", result.lower())

    def test_refuses_multiple_matching_definitions(self):
        source = (
            "FUNCTION ColorBGR RETURNS INTEGER (): RETURN 1. END FUNCTION.\n"
            "FUNCTION colorbgr RETURNS INTEGER (): RETURN 2. END FUNCTION."
        )
        self.assertIsNone(extract_oracle_function(source, "ColorBGR"))

    def test_extracts_and_rejects_ambiguous_procedure_definitions(self):
        source = "PROCEDURE P: RETURN. END PROCEDURE."
        self.assertEqual(source, extract_oracle_procedure(source, "P"))
        self.assertIsNone(extract_oracle_procedure(source + "\n" + source, "P"))

    def test_procedure_extraction_ignores_nested_comments_and_strings(self):
        source = "/* PROCEDURE P: END PROCEDURE. /* nested */ */\nPROCEDURE P PRIVATE: MESSAGE 'END PROCEDURE.'. // END PROCEDURE.\nEND PROCEDURE."
        self.assertEqual("PROCEDURE P PRIVATE: MESSAGE 'END PROCEDURE.'. // END PROCEDURE.\nEND PROCEDURE.", extract_oracle_procedure(source, "P"))

    def test_procedure_extraction_captures_lowercase_header_and_nested_blocks_only(self):
        source = """   procedure calcula-linhas.
DEFINE INPUT PARAMETER ip-prod AS INTEGER LIKE tt-item.desc-prod.
def output parameter op-linha AS INTEGER LIKE tt-item.nr-lin-descricao.
DO:
  ASSIGN op-linha = ip-prod.
END.
END.
MESSAGE 'main'.
"""
        result = extract_oracle_procedure(source, "CALCULA-LINHAS")
        self.assertIsNotNone(result)
        self.assertTrue(result.startswith("procedure calcula-linhas."))
        self.assertIn("tt-item.nr-lin-descricao.", result)
        self.assertTrue(result.rstrip().endswith("END."))
        self.assertNotIn("MESSAGE 'main'.", result)

    def test_procedure_extraction_rejects_nested_routines_and_unbalanced_body(self):
        self.assertIsNone(extract_oracle_procedure("PROCEDURE P: PROCEDURE Q: END PROCEDURE. END PROCEDURE.", "P"))
        self.assertIsNone(extract_oracle_procedure("PROCEDURE P: MESSAGE 'x'.", "P"))

    def test_procedure_extraction_ignores_keyword_lookalikes_and_attributes(self):
        source = '''PROCEDURE P:
  x = obj:END.
  x = x:DO.
  x = end-date + do-it + my-procedure.
  MESSAGE "END.".
  /* /* END. */ */
  DO WHILE h:VALID:
    CASE x:
      WHEN 1 THEN DO:
        x = 2.
      END.
    END CASE.
  END.
  x = 3.
END PROCEDURE.
MESSAGE "after".
'''
        result = extract_oracle_procedure(source, "P")
        self.assertIsNotNone(result)
        self.assertTrue(result.endswith("END PROCEDURE."))
        self.assertNotIn('MESSAGE "after".', result)
        self.assertIn("x = obj:END.", result)
        self.assertIn("x = x:DO.", result)

    def test_procedure_extraction_does_not_treat_attribute_end_as_boundary(self):
        source = "PROCEDURE P: x = obj:END. x = 2. END PROCEDURE."
        self.assertEqual(source, extract_oracle_procedure(source, "P"))

    def test_procedure_command_parser_handles_attribute_colons_and_nested_blocks(self):
        source = '''PROCEDURE P PRIVATE:
  DO WHILE tt.flag:
    IF a.b = 1 THEN DO:
      x = 1.5.
    END.
    FOR EACH tt WHERE tt.x = 1:
      REPEAT WHILE i < 1.5:
        x = obj:END.
      END.
    END.
    CASE tt.k:
      WHEN 1 THEN DO:
        MESSAGE "END.".
      END.
    END CASE.
  END.
  bloco:
  DO:
    x = 2.
  END.
END.
MESSAGE "main".
'''
        result = extract_oracle_procedure(source, "P")
        self.assertEqual(source[:source.index('MESSAGE "main".')].rstrip(), result)

    def test_procedure_command_parser_refuses_ambiguous_colon_and_unbalanced_end_case(self):
        self.assertIsNone(extract_oracle_procedure("PROCEDURE P: WHEN 1 THEN: x = 1. END.", "P"))
        self.assertIsNone(extract_oracle_procedure("PROCEDURE P: END CASE. x = 1.", "P"))

    def test_procedure_command_parser_rejects_nested_routines_with_either_terminator(self):
        nested = (
            "PROCEDURE Q.",
            "PROCEDURE Q:",
            "FUNCTION f RETURNS INTEGER.",
            "FUNCTION f RETURNS INTEGER FORWARD.",
        )
        for declaration in nested:
            source = f"PROCEDURE P: {declaration} x = 1. END. x = 2. END PROCEDURE."
            with self.subTest(declaration=declaration):
                self.assertIsNone(extract_oracle_procedure(source, "P"))

    def test_procedure_command_parser_does_not_reject_routine_word_lookalikes(self):
        source = "PROCEDURE P: RUN proc-x. x = my-procedure. obj:PROCEDURE. END PROCEDURE."
        self.assertEqual(source, extract_oracle_procedure(source, "P"))

    def test_like_adaptation_does_not_consume_declaration_period(self):
        from progress_decompiler.function_gate import adapt_oracle_procedure
        source = "PROCEDURE P: DEFINE OUTPUT PARAMETER r LIKE tt.field. END PROCEDURE."
        adapted, names = adapt_oracle_procedure(source, "P", [{"name": "r", "type": 4}])
        self.assertEqual(["P.r"], names)
        self.assertIn("r AS INTEGER.", adapted)

    def test_parameter_vectors_cover_long_character_literals(self):
        values = [v[0] for v in parameter_vectors(["CHARACTER"])]
        self.assertIn('"' + 'a' * 40 + '"', values)
        self.assertIn('"' + 'b c' * 40 + '"', values)
        self.assertIn('"' + 'z' * 260 + '"', values)

    def test_parameterless_procedure_harness_uses_run_without_parentheses(self):
        source = "PROCEDURE P: RETURN. END PROCEDURE."
        harness, vectors = build_program_harness("P", "PROCEDURE", [source], [source], [], oracle_source=source)
        self.assertEqual([()], vectors)
        self.assertIn("RUN Rec_P.", harness)
        self.assertNotIn("RUN Rec_P ().", harness)

    def test_matches_procedure_oracle_from_unique_same_basename_w_source(self):
        from progress_decompiler.function_gate import _select_oracle_path
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            r_code = root / "dvrt01a.r"
            source_w = root / "dvrt01a.w"
            unrelated_p = root / "dvrt01.p"
            r_code.write_bytes(b"R-code")
            source_text = "PROCEDURE time-string-to-int:\nEND PROCEDURE."
            source_w.write_bytes(source_text.encode("cp850"))
            unrelated_p.write_text("PROCEDURE other: END PROCEDURE.", encoding="cp850")
            selected, candidates = _select_oracle_path(r_code, root)
            self.assertEqual(source_w.resolve(), selected)
            self.assertEqual([source_w.resolve()], candidates)
            oracle = selected.read_bytes().decode("cp850")
            self.assertEqual(source_text, extract_oracle_procedure(oracle, "time-string-to-int"))

    def test_refuses_ambiguous_same_basename_p_and_w_oracles(self):
        from progress_decompiler.function_gate import _select_oracle_path
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            r_code = root / "unit.r"
            r_code.write_bytes(b"R-code")
            (root / "unit.p").write_text("", encoding="cp850")
            (root / "unit.w").write_text("", encoding="cp850")
            selected, candidates = _select_oracle_path(r_code, root)
            self.assertIsNone(selected)
            self.assertEqual({(root / "unit.p").resolve(), (root / "unit.w").resolve()}, set(candidates))


class HarnessTests(unittest.TestCase):
    def test_procedure_harness_modes_return_value_vectors_and_reset(self):
        procedure = ("PROCEDURE P:\nDEFINE INPUT PARAMETER a AS INTEGER NO-UNDO.\n"
                     "DEFINE OUTPUT PARAMETER b AS INTEGER NO-UNDO.\n"
                     "DEFINE INPUT-OUTPUT PARAMETER c AS INTEGER NO-UNDO.\nEND PROCEDURE.")
        harness, vectors = build_program_harness(
            "P", "PROCEDURE", [procedure], [procedure],
            [{"name": "a", "mode": 1, "type": 4}, {"name": "b", "mode": 2, "type": 4},
             {"name": "c", "mode": 3, "type": 4}], oracle_source=procedure,
        )
        self.assertEqual(parameter_vectors(["INTEGER", "INTEGER"]), vectors)
        self.assertIn("RUN zz_reset_rv.", harness)
        self.assertIn("RUN Rec_P (INPUT", harness)
        self.assertIn("OUTPUT pv_1", harness)
        self.assertIn("INPUT-OUTPUT pv_2", harness)
        self.assertIn('"RV=" + (IF RETURN-VALUE = ? THEN "U" ELSE "V" + STRING(LENGTH(STRING(RETURN-VALUE)))', harness)
        self.assertIn('(IF pv_1 = ? THEN "U" ELSE "V" + STRING(LENGTH(STRING(pv_1)))', harness)
        self.assertNotIn('";"', harness)
        self.assertNotIn('"<?>"', harness)

    def test_framed_scalar_protocol_has_no_unknown_or_delimiter_collisions(self):
        def frame(value):
            return "U" if value is None else f"V{len(value)}:{value}"
        self.assertNotEqual(frame("a;b") + frame("c"), frame("a") + frame("b;c"))
        self.assertNotEqual(frame(None), frame("<?>"))
        self.assertNotEqual(frame(""), frame(None))

    def test_function_return_value_uses_unknown_and_length_frames(self):
        function = "FUNCTION F RETURNS CHARACTER (): RETURN \"x\". END FUNCTION."
        harness, _ = build_harness("F", function, function, [])
        self.assertIn("rawR = STRING(Rec_F()).", harness)
        self.assertIn('vR = (IF rawR = ? THEN "U" ELSE "V" + STRING(LENGTH(rawR)) + ":" + rawR).', harness)
        self.assertNotIn('THEN "<?>"', harness)

    def test_procedure_vectors_skip_output_only_parameters(self):
        procedure = "PROCEDURE P: END PROCEDURE."
        _harness, vectors = build_program_harness(
            "P", "PROCEDURE", [procedure], [procedure],
            [{"name": "out", "mode": 2, "type": 4}], oracle_source=procedure,
        )
        self.assertEqual([()], vectors)

    def test_oracle_like_adaptation_tracks_only_supported_signatures(self):
        from progress_decompiler.function_gate import adapt_oracle_procedure
        source = "PROCEDURE P: DEFINE INPUT PARAMETER x LIKE table.field. END PROCEDURE."
        adapted, names = adapt_oracle_procedure(source, "P", [{"name": "x", "type": 4}])
        self.assertIn("PARAMETER x AS INTEGER", adapted)
        self.assertEqual(["P.x"], names)
        unchanged, names = adapt_oracle_procedure(source, "P", [{"name": "other", "type": 4}])
        self.assertIn("x LIKE table.field", unchanged)
        self.assertEqual([], names)

    def test_timeout_timer_brackets_function_and_procedure_calls(self):
        function = "FUNCTION F RETURNS INTEGER (): RETURN 1. END FUNCTION."
        harness, _ = build_harness("F", function, function, [])
        self.assertIn("DEFINE VARIABLE iT AS INT64 NO-UNDO.", harness)
        self.assertEqual(2, harness.count("iT = ETIME."))
        self.assertEqual(2, harness.count("IF ETIME - iT >= 2500 THEN"))
        procedure = "PROCEDURE P: END PROCEDURE."
        proc_harness, _ = build_program_harness("P", "PROCEDURE", [procedure], [procedure], [], oracle_source=procedure)
        self.assertEqual(2, proc_harness.count("iT = ETIME."))
        self.assertEqual(2, proc_harness.count("IF ETIME - iT >= 2500 THEN"))

    def test_decoded_procedure_without_oracle_is_reported_without_harness(self):
        from progress_decompiler.function_gate import _procedure_reachable_sources
        procedure = {"name": "P", "status": "decoded", "abl": "PROCEDURE P: END PROCEDURE."}
        rec, ora, missing, no_oracle, adapted = _procedure_reachable_sources("P", [], [procedure], "")
        self.assertEqual(([], [], [], ["P"], []), (rec, ora, missing, no_oracle, adapted))

    def test_run_dependency_on_refused_procedure_is_not_reported_validated(self):
        from progress_decompiler.function_gate import _procedure_reachable_sources
        caller = {"name": "Caller", "status": "decoded", "abl": "PROCEDURE Caller:\n  RUN Missing.\nEND PROCEDURE."}
        missing_proc = {"name": "Missing", "status": "refused", "reason": "unsupported body"}
        oracle = "PROCEDURE Caller:\n  RUN Missing.\nEND PROCEDURE."
        rec, ora, missing, no_oracle, _adapted = _procedure_reachable_sources(
            "Caller", [], [caller, missing_proc], oracle)
        self.assertEqual(["missing"], missing)
        self.assertEqual([], no_oracle)

    def test_procedure_decode_error_survives_empty_decode_result(self):
        from progress_decompiler.function_gate import run_function_gate
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); corpus = root / "corpus"; corpus.mkdir()
            source = corpus / "bad.r"; source.write_bytes(b"input")
            config = OpenEdgeConfig(root / "compiler", root, root)
            with patch("progress_decompiler.function_gate.openedge.validate_openedge_config"), \
                 patch("progress_decompiler.function_gate.function_decoder.decode_functions", return_value=[]), \
                 patch("progress_decompiler.function_gate.function_decoder.decode_procedures", side_effect=ValueError("procedure pool corrupt")):
                result = run_function_gate([source], corpus_root=corpus, output_dir=root / "out", config=config)
            self.assertEqual("ValueError: procedure pool corrupt", result["files"][0]["procedure_decode_error"])

    def test_harness_unreachable_warning_is_retained(self):
        from progress_decompiler.function_gate import _compiler_warnings
        warning = "Statement will not be reached. (15090)"
        self.assertEqual([warning], _compiler_warnings("", warning + "\nother"))

    def test_length_framed_results_preserve_chr1_pipes_and_newlines(self):
        from progress_decompiler.function_gate import parse_harness_bytes
        messages = {(0, "REC"): [], (0, "ORA"): []}
        for newline in (b"\n", b"\r\n"):
            rec, ora = "a\x01|b\r\nc", "a\x01|b\r\nc"
            data = (b"@@F|0|" + str(len(rec)).encode() + b"|" + rec.encode("cp850") + b"|" +
                    str(len(ora)).encode() + b"|" + ora.encode("cp850") + newline + b"END-OF-HARNESS" + newline)
            calls = parse_harness_bytes(data, [()], messages, "F")
            self.assertEqual(rec, calls[0]["value_rec"])
            self.assertEqual("SAME", calls[0]["status"])

    def test_length_framed_results_report_truncated_position(self):
        from progress_decompiler.function_gate import parse_harness_bytes
        with self.assertRaisesRegex(ValueError, "truncated result value at position"):
            parse_harness_bytes(b"@@F|0|5|ab", [()], {(0, "REC"): [], (0, "ORA"): []}, "F")

    def test_oracle_original_forward_filtered_to_reachable_functions(self):
        f = "FUNCTION F RETURNS INTEGER (): RETURN Helper(). END FUNCTION."
        helper = "FUNCTION Helper RETURNS INTEGER (): RETURN 1. END FUNCTION."
        source = "FUNCTION Helper RETURNS INTEGER ( ) FORWARD.\nFUNCTION Unused RETURNS INTEGER () FORWARD.\n" + f + helper
        harness, _ = build_harness("F", f, f, [], reconstructed_functions=[f, helper],
                                   oracle_functions=[f, helper], oracle_source=source)
        self.assertIn("FUNCTION Ora_Helper RETURNS INTEGER ( ) FORWARD.", harness)
        self.assertNotIn("FUNCTION Ora_Unused", harness)
        self.assertNotIn("FUNCTION Ora_F RETURNS INTEGER () FORWARD.", harness)

    def test_result_values_can_contain_pipe(self):
        messages = {(0, "REC"): [], (0, "ORA"): []}
        calls = parse_harness_rows(["F\x010\x01a|b\x01a|b", "END-OF-HARNESS"], [()], messages, "F")
        self.assertEqual("SAME", calls[0]["status"])
        self.assertEqual("a|b", calls[0]["value_rec"])

    def test_harness_emits_forward_prototypes_and_chr1_four_field_rows(self):
        function = "FUNCTION F RETURNS INTEGER (): RETURN Helper(). END FUNCTION."
        helper = "FUNCTION Helper RETURNS INTEGER (): RETURN 1. END FUNCTION."
        harness, _ = build_harness("F", function, function, [],
                                   reconstructed_functions=[function, helper],
                                   oracle_functions=[function, helper])
        self.assertIn("FUNCTION Rec_F RETURNS INTEGER () FORWARD.", harness)
        self.assertIn("FUNCTION Rec_Helper RETURNS INTEGER () FORWARD.", harness)
        self.assertNotIn("FUNCTION Ora_F RETURNS INTEGER () FORWARD.", harness)
        self.assertIn('STRING(LENGTH(vR)) "|" vR "|" STRING(LENGTH(vO)) "|" vO "~n".', harness)

    def test_harness_rows_reject_wrong_field_count(self):
        with self.assertRaisesRegex(ValueError, "invalid harness output"):
            parse_harness_rows(["0\x011\x011", "END-OF-HARNESS"], [()],
                               {(0, "REC"): [], (0, "ORA"): []})

    def test_reconstructed_source_compilation_includes_forward_prototypes(self):
        from progress_decompiler.function_gate import run_function_gate

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            corpus = root / "corpus"
            corpus.mkdir()
            binary = corpus / "sample.r"
            binary.write_bytes(b"input")
            (corpus / "sample.p").write_text(
                "FUNCTION F RETURNS INTEGER (): RETURN Helper(). END FUNCTION.\n"
                "FUNCTION Helper RETURNS INTEGER (): RETURN 1. END FUNCTION.", encoding="cp850")
            decoded = [
                {"name": "F", "status": "decoded", "block_offset": 0,
                 "abl": "FUNCTION F RETURNS INTEGER (): RETURN Helper(). END FUNCTION."},
                {"name": "Helper", "status": "decoded", "block_offset": 1,
                 "abl": "FUNCTION Helper RETURNS INTEGER (): RETURN 1. END FUNCTION."},
            ]
            captured = []

            def compile_one(reconstructed, *args):
                captured.append(reconstructed.read_bytes().decode("cp850"))
                return {"status": "not-compiled"}

            with patch("progress_decompiler.function_gate.openedge.validate_openedge_config"), \
                 patch("progress_decompiler.function_gate.function_decoder.decode_functions", return_value=decoded), \
                 patch("progress_decompiler.function_gate.openedge._compile_one", side_effect=compile_one):
                run_function_gate([binary], corpus_root=corpus, output_dir=root / "out",
                                  config=OpenEdgeConfig(root / "compiler", root, root))
            self.assertIn("FUNCTION F RETURNS INTEGER () FORWARD.", captured[0])
            self.assertIn("FUNCTION Helper RETURNS INTEGER () FORWARD.", captured[0])
            self.assertLess(captured[0].index("FUNCTION Helper RETURNS INTEGER () FORWARD."),
                            captured[0].index("FUNCTION F RETURNS INTEGER ():"))

    def test_reconstructed_and_oracle_names_are_isolated(self):
        harness, vectors = build_harness(
            "ColorBGR",
            "FUNCTION ColorBGR RETURNS INTEGER (): RETURN 1. END FUNCTION.",
            "FUNCTION ColorBGR RETURNS INTEGER (): RETURN 2. END FUNCTION.",
            ["INTEGER", "CHARACTER", "LOGICAL"],
        )
        self.assertIn("Rec_ColorBGR", harness)
        self.assertIn("Ora_ColorBGR", harness)
        self.assertEqual(len(vectors), harness.count("CATCH eR AS Progress.Lang.Error"))
        self.assertEqual(len(vectors), harness.count("CATCH eO AS Progress.Lang.Error"))
        self.assertIn("END-OF-HARNESS", harness)
        self.assertEqual(2 * len(vectors), harness.count("DO STOP-AFTER 3 ON STOP UNDO, LEAVE:"))
        self.assertEqual(4 * len(vectors), harness.count('= "TIMEOUT".'))
        self.assertNotEqual([], vectors)
        self.assertLessEqual(len(vectors), 96)

    def test_renames_declarations_and_calls_but_not_strings(self):
        reconstructed = 'FUNCTION ColorBGR RETURNS INTEGER (): RETURN Helper(ColorBGR()). END FUNCTION. /* "ColorBGR" */'
        oracle = 'FUNCTION ColorBGR RETURNS INTEGER (): RETURN Helper(ColorBGR()). END FUNCTION.'
        rec_helper = "FUNCTION Helper RETURNS INTEGER (INPUT n AS INTEGER): RETURN n. END FUNCTION."
        ora_helper = "FUNCTION Helper RETURNS INTEGER (INPUT n AS INTEGER): RETURN n. END FUNCTION."
        harness, _ = build_harness("ColorBGR", reconstructed, oracle, [],
                                   reconstructed_functions=[rec_helper, reconstructed],
                                   oracle_functions=[ora_helper, oracle])
        self.assertIn("FUNCTION Rec_ColorBGR", harness)
        self.assertIn("RETURN Rec_Helper(Rec_ColorBGR())", harness)
        self.assertIn("RETURN Ora_Helper(Ora_ColorBGR())", harness)
        self.assertIn('"ColorBGR"', harness)

    def test_rename_function_calls_leaves_strings_unchanged(self):
        source = 'FUNCTION F RETURNS CHARACTER (): RETURN "Helper()" + Helper(). END FUNCTION. /* Helper() */'
        renamed = rename_function_calls(source, ["F", "Helper"], "Rec_")
        self.assertIn("FUNCTION Rec_F", renamed)
        self.assertIn("Rec_Helper()", renamed)
        self.assertIn('"Helper()"', renamed)
        self.assertIn("/* Helper() */", renamed)

    def test_missing_oracle_dependency_is_marked_not_decoded(self):
        from progress_decompiler.function_gate import run_function_gate

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            corpus = root / "corpus"
            corpus.mkdir()
            source = corpus / "plain.r"
            source.write_bytes(b"input")
            config = OpenEdgeConfig(root / "compiler", root, root)
            decoded = [{"name": "F", "status": "decoded", "block_offset": 0,
                        "abl": "FUNCTION F RETURNS INTEGER (): RETURN Helper(). END FUNCTION."}]
            oracle_path = corpus / "plain.p"
            oracle_path.write_text("FUNCTION F RETURNS INTEGER (): RETURN Helper(). END FUNCTION.\nFUNCTION Helper RETURNS INTEGER (): RETURN Deep(). END FUNCTION.\nFUNCTION Deep RETURNS INTEGER (): RETURN 1. END FUNCTION.", encoding="cp850")
            with patch("progress_decompiler.function_gate.openedge.validate_openedge_config"), \
                 patch("progress_decompiler.function_gate.function_decoder.decode_functions", return_value=decoded), \
                 patch("progress_decompiler.function_gate.openedge._compile_one", return_value={"status": "compiled"}), \
                 patch("progress_decompiler.function_gate.subprocess.run") as run:
                result = run_function_gate([source], corpus_root=corpus, output_dir=root / "out", config=config)
            self.assertEqual("dependency-not-decoded", result["files"][0]["functions"][0]["behaviour"])
            self.assertEqual({"helper", "deep"}, {name.casefold() for name in result["files"][0]["functions"][0]["dependencies"]})
            harness = (root / "out" / "plain" / "F-harness.p").read_bytes().decode("cp850")
            self.assertIn("FUNCTION Ora_Helper", harness)
            self.assertIn("FUNCTION Ora_Deep", harness)
            self.assertIn("RETURN Ora_Helper()", harness)
            run.assert_not_called()

    def test_missing_oracle_is_not_executed_or_approved(self):
        from progress_decompiler.function_gate import run_function_gate

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            corpus = root / "corpus"
            corpus.mkdir()
            source = corpus / "plain.r"
            source.write_bytes(b"input")
            config = OpenEdgeConfig(root / "compiler", root, root)
            decoded = [{"name": "F", "status": "decoded", "block_offset": 0,
                        "abl": "FUNCTION F RETURNS INTEGER (): RETURN 1. END FUNCTION."}]
            with patch("progress_decompiler.function_gate.openedge.validate_openedge_config"), \
                 patch("progress_decompiler.function_gate.function_decoder.decode_functions", return_value=decoded), \
                 patch("progress_decompiler.function_gate.openedge._compile_one", return_value={"status": "compiled"}), \
                 patch("progress_decompiler.function_gate.subprocess.run") as run:
                result = run_function_gate([source], corpus_root=corpus, output_dir=root / "out", config=config)
            self.assertEqual("no-oracle", result["files"][0]["functions"][0]["behaviour"])
            run.assert_not_called()

    def test_explicit_oracle_filename_is_used_and_hashed(self):
        from hashlib import sha256
        from progress_decompiler.function_gate import run_function_gate

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            corpus = root / "corpus"
            corpus.mkdir()
            source = corpus / "compiled.r"
            source.write_bytes(b"input")
            default_oracle = corpus / "compiled.p"
            default_oracle.write_text(
                "FUNCTION F RETURNS INTEGER (): RETURN Helper(). END FUNCTION.\n"
                "FUNCTION Helper RETURNS INTEGER (): RETURN 11. END FUNCTION.", encoding="cp850")
            selected_oracle = corpus / "source.p"
            selected_bytes = (b"FUNCTION F RETURNS INTEGER (): RETURN Helper(). END FUNCTION.\n"
                              b"FUNCTION Helper RETURNS INTEGER (): RETURN 22. END FUNCTION.")
            selected_oracle.write_bytes(selected_bytes)
            config = OpenEdgeConfig(root / "compiler", root, root)
            decoded = [
                {"name": "F", "status": "decoded", "block_offset": 0,
                 "abl": "FUNCTION F RETURNS INTEGER (): RETURN Helper(). END FUNCTION."},
                {"name": "Helper", "status": "decoded", "block_offset": 1,
                 "abl": "FUNCTION Helper RETURNS INTEGER (): RETURN 1. END FUNCTION."},
            ]

            def successful_run(args, **kwargs):
                result_name, message_name = args[args.index("-param") + 1].split("|")
                harness_text = Path(args[args.index("-p") + 1]).read_bytes().decode("cp850")
                name = re.search(r"CALL\|([^|]+)\|0\|REC", harness_text).group(1)
                Path(result_name).write_bytes((f"@@{name}|0|1|1|1|1\nEND-OF-HARNESS\n").encode("cp850"))
                Path(message_name).write_text(f"CALL|{name}|0|REC\nCALL|{name}|0|ORA\n", encoding="cp850")
                return subprocess.CompletedProcess(args, 0, stdout=b"", stderr=b"")

            with patch("progress_decompiler.function_gate.openedge.validate_openedge_config"), \
                 patch("progress_decompiler.function_gate.function_decoder.decode_functions", return_value=decoded), \
                 patch("progress_decompiler.function_gate.openedge._compile_one", return_value={"status": "compiled"}), \
                 patch("progress_decompiler.function_gate.subprocess.run", side_effect=successful_run) as run:
                result = run_function_gate(
                    [source], corpus_root=corpus, output_dir=root / "explicit-out", config=config,
                    oracle_filename="source.p")
            function = result["files"][0]["functions"][0]
            self.assertEqual(sha256(selected_bytes).hexdigest(), result["files"][0]["oracle_sha256"])
            self.assertEqual("same", function["behaviour"])
            harness = (root / "explicit-out" / "compiled" / "F-harness.p").read_bytes().decode("cp850")
            self.assertIn("RETURN Ora_Helper()", harness)
            self.assertEqual(2, run.call_count)

            with patch("progress_decompiler.function_gate.openedge.validate_openedge_config"), \
                 patch("progress_decompiler.function_gate.function_decoder.decode_functions", return_value=decoded), \
                 patch("progress_decompiler.function_gate.openedge._compile_one", return_value={"status": "compiled"}), \
                 patch("progress_decompiler.function_gate.subprocess.run", side_effect=successful_run) as run:
                default_result = run_function_gate(
                    [source], corpus_root=corpus, output_dir=root / "default-out", config=config)
            self.assertEqual(sha256(default_oracle.read_bytes()).hexdigest(),
                             default_result["files"][0]["oracle_sha256"])
            self.assertEqual("same", default_result["files"][0]["functions"][0]["behaviour"])
            self.assertEqual(2, run.call_count)

    def test_explicit_oracle_filename_rejects_path_traversal(self):
        from progress_decompiler.function_gate import run_function_gate

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            corpus = root / "corpus"
            corpus.mkdir()
            source = corpus / "input.r"
            source.write_bytes(b"input")
            with self.assertRaisesRegex(ValueError, "single filename"):
                run_function_gate([source], corpus_root=corpus, output_dir=root / "out",
                                  config=OpenEdgeConfig(root / "compiler", root, root),
                                  oracle_filename="../source.p")

    def test_explicit_oracle_filename_rejects_non_source_extension(self):
        from progress_decompiler.function_gate import run_function_gate
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            corpus = root / "corpus"
            corpus.mkdir()
            source = corpus / "input.r"
            source.write_bytes(b"input")
            with self.assertRaisesRegex(ValueError, r"\.p or \.w"):
                run_function_gate([source], corpus_root=corpus, output_dir=root / "out",
                                  config=OpenEdgeConfig(root / "compiler", root, root),
                                  oracle_filename="source.txt")


class FunctionGateDecisionTests(unittest.TestCase):
    """Exercise parsing and approval decisions with a mocked OpenEdge process."""

    def _run_gate(self, root, rows_factory, messages_factory):
        from progress_decompiler.function_gate import run_function_gate

        corpus = root / "corpus"
        corpus.mkdir()
        source = corpus / "plain.r"
        source.write_bytes(b"input")
        (corpus / "plain.p").write_text(
            "FUNCTION F RETURNS INTEGER (): RETURN 1. END FUNCTION.", encoding="cp850")
        config = OpenEdgeConfig(root / "compiler", root, root)
        decoded = [{"name": "F", "status": "decoded", "block_offset": 0,
                    "abl": "FUNCTION F RETURNS INTEGER (): RETURN 1. END FUNCTION."}]

        def mocked_run(args, **kwargs):
            result_name, message_name = args[args.index("-param") + 1].split("|")
            harness_text = Path(args[args.index("-p") + 1]).read_bytes().decode("cp850")
            name = re.search(r"CALL\|([^|]+)\|0\|REC", harness_text).group(1)
            vectors = len(re.findall(r"CALL\|" + re.escape(name) + r"\|\d+\|REC", harness_text))
            rows = rows_factory(vectors)
            framed = []
            for row in rows:
                if row == "END-OF-HARNESS":
                    framed.append(row)
                    continue
                parts = row.split("\x01")
                if len(parts) != 4:
                    framed.append("invalid")
                    continue
                name, index, rec, ora = parts
                framed.append(f"@@{name}|{index}|{len(rec)}|{rec}|{len(ora)}|{ora}")
            Path(result_name).write_bytes(("\n".join(framed) + "\n").encode("cp850"))
            Path(message_name).write_text("\n".join(messages_factory(name, vectors)) + "\n", encoding="cp850")
            return subprocess.CompletedProcess(args, 0, stdout=b"", stderr=b"")

        with patch("progress_decompiler.function_gate.openedge.validate_openedge_config"), \
             patch("progress_decompiler.function_gate.function_decoder.decode_functions", return_value=decoded), \
             patch("progress_decompiler.function_gate.openedge._compile_one", return_value={"status": "compiled"}), \
             patch("progress_decompiler.function_gate.subprocess.run", side_effect=mocked_run):
            return run_function_gate([source], corpus_root=corpus, output_dir=root / "out", config=config)

    @staticmethod
    def _messages(name, count, rec, ora):
        return [line for index in range(count) for side, message in (("REC", rec), ("ORA", ora))
                for line in ([f"CALL|{name}|{index}|{side}"] + ([message] if message else []))]

    def test_equal_nonempty_messages_are_counted_but_do_not_approve(self):
        for value in ("1", "ERR:78"):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as temporary:
                result = self._run_gate(
                    Path(temporary), lambda count: [*(f"F\x01{i}\x01{value}\x01{value}" for i in range(count)), "END-OF-HARNESS"],
                    lambda name, count: self._messages(name, count, "same diagnostic", "same diagnostic"))
                function = result["files"][0]["functions"][0]
                self.assertEqual("no-same", function["behaviour"])
                self.assertGreater(function["counts"]["messages_equal"], 0)
                self.assertEqual("SAME-ERROR" if value.startswith("ERR:") else "SAME", function["calls"][0]["status"])

    def test_procedure_uses_same_silent_only_approval_rule_as_function(self):
        from progress_decompiler.function_gate import _unit_behaviour
        silent = [{"status": "SAME", "messages_rec": [], "messages_ora": []}]
        matching_diagnostics = [{"status": "SAME", "messages_rec": ["warning"], "messages_ora": ["warning"]}]
        self.assertEqual("same", _unit_behaviour(silent))
        self.assertEqual("no-same", _unit_behaviour(matching_diagnostics))

    def test_different_messages_produce_diff(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = self._run_gate(
                Path(temporary), lambda count: [*(f"F\x01{i}\x011\x011" for i in range(count)), "END-OF-HARNESS"],
                lambda name, count: self._messages(name, count, "REC diagnostic", "ORA diagnostic"))
            function = result["files"][0]["functions"][0]
            self.assertEqual("DIFF", function["calls"][0]["status"])
            self.assertEqual("diff", function["behaviour"])

    def test_missing_terminator_and_messages_before_marker_are_run_failed(self):
        cases = (
            (lambda count: [*(f"F\x01{i}\x011\x011" for i in range(count))],
             lambda name, count: self._messages(name, count, "", "")),
            (lambda count: [*(f"F\x01{i}\x011\x011" for i in range(count)), "END-OF-HARNESS"],
             lambda name, count: ["orphan message", *self._messages(name, count, "", "")]),
        )
        for rows, messages in cases:
            with self.subTest(case=cases.index((rows, messages))), tempfile.TemporaryDirectory() as temporary:
                result = self._run_gate(Path(temporary), rows, messages)
                self.assertEqual("run-failed", result["files"][0]["functions"][0]["behaviour"])

    def test_invalid_row_is_run_failed_with_reason(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = self._run_gate(Path(temporary),
                lambda count: [*(f"F\x01{i}\x011" for i in range(count)), "END-OF-HARNESS"],
                lambda name, count: self._messages(name, count, "", ""))
            function = result["files"][0]["functions"][0]
            self.assertEqual("run-failed", function["behaviour"])
            self.assertIn("position", function["reason"])

    def test_timeout_is_run_failed_and_stops_when_requested(self):
        from progress_decompiler.function_gate import run_function_gate
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            corpus = root / "corpus"
            corpus.mkdir()
            source = corpus / "sample.r"
            source.write_bytes(b"input")
            (corpus / "sample.p").write_text("FUNCTION F RETURNS INTEGER (): RETURN 1. END FUNCTION.", encoding="cp850")
            decoded = [{"name": "F", "status": "decoded", "block_offset": 0,
                        "abl": "FUNCTION F RETURNS INTEGER (): RETURN 1. END FUNCTION."}]
            config = OpenEdgeConfig(root / "compiler", root, root)
            with patch("progress_decompiler.function_gate.openedge.validate_openedge_config"), \
                 patch("progress_decompiler.function_gate.function_decoder.decode_functions", return_value=decoded), \
                 patch("progress_decompiler.function_gate.openedge._compile_one", return_value={"status": "compiled"}), \
                 patch("progress_decompiler.function_gate.subprocess.run", side_effect=subprocess.TimeoutExpired("harness", 1)):
                result = run_function_gate([source], corpus_root=corpus, output_dir=root / "out1", config=config)
                self.assertEqual("run-failed", result["files"][0]["functions"][0]["behaviour"])
                with self.assertRaisesRegex(RuntimeError, "run-failed: harness timeout"):
                    run_function_gate([source], corpus_root=corpus, output_dir=root / "out2", config=config, stop_on_failure=True)


@unittest.skipUnless(
    os.environ.get("PROGRESS_R_OPENEDGE_DLC"),
    "set PROGRESS_R_OPENEDGE_DLC to enable the OpenEdge function gate",
)
class FunctionGateOpenEdgeTests(unittest.TestCase):
    def test_colorbgr_has_same_calls_and_no_diff(self):
        from progress_decompiler.function_gate import run_function_gate

        dlc = Path(os.environ["PROGRESS_R_OPENEDGE_DLC"])
        if not dlc.is_dir():
            self.skipTest(f"OpenEdge DLC is not an existing directory: {dlc}")
        executable = dlc / "bin" / "_progres.exe"
        if not executable.is_file():
            self.skipTest(f"OpenEdge compiler not found: {executable}")
        source = REPO_ROOT / "referencias" / "dvbb01.r"
        if not source.is_file():
            self.skipTest(f"reference evidence not present: {source}")

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wrkdir = root / "wrkdir"
            wrkdir.mkdir()
            report = run_function_gate(
                [source],
                corpus_root=REPO_ROOT / "referencias",
                output_dir=root / "out",
                config=OpenEdgeConfig(executable=executable, dlc=dlc, wrkdir=wrkdir),
            )

        files = report["files"]
        functions = [function for file_report in files for function in file_report["functions"]]
        color = next(function for function in functions if function["name"].lower() == "colorbgr")
        calls = color["calls"]
        self.assertTrue(any(call["status"] == "SAME" for call in calls))
        self.assertFalse(any(call["status"] == "DIFF" for call in calls))
        self.assertEqual("same", color["behaviour"])

    def test_dvcs05b_approved_functions_have_no_diff(self):
        from progress_decompiler.function_gate import run_function_gate

        dlc = Path(os.environ["PROGRESS_R_OPENEDGE_DLC"])
        if not dlc.is_dir() or not (dlc / "bin" / "_progres.exe").is_file():
            self.skipTest("OpenEdge compiler unavailable")
        source = REPO_ROOT / "referencias" / "dvcs05b.r"
        if not source.is_file():
            self.skipTest(f"reference evidence not present: {source}")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wrkdir = root / "wrkdir"
            wrkdir.mkdir()
            report = run_function_gate([source], corpus_root=REPO_ROOT / "referencias", output_dir=root / "out",
                                       config=OpenEdgeConfig(executable=dlc / "bin" / "_progres.exe", dlc=dlc, wrkdir=wrkdir))
        approved = {"fnisserienfe", "normalizaref", "nvlref"}
        functions = [f for file_report in report["files"] for f in file_report["functions"] if f["name"].lower() in approved]
        self.assertEqual(approved, {f["name"].lower() for f in functions})
        self.assertTrue(all(f["behaviour"] == "same" for f in functions))
        self.assertTrue(all(f["calls"] for f in functions))
        self.assertFalse(any(call["status"] == "DIFF" for f in functions for call in f.get("calls", [])))


if __name__ == "__main__":
    unittest.main()
