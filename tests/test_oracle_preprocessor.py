"""Oracle extraction around preprocessor lines (stage 33).

Directives between routines and AppBuilder section markers are accepted; conditionals
and defines inside a body, headers under an open or unbalanced conditional, and inline
directives are refused with an explicit reason. Nothing chooses an &IF branch.
"""
from __future__ import annotations

import unittest

from progress_decompiler.function_gate import (
    extract_oracle_function,
    extract_oracle_procedure,
    oracle_extraction,
)


PROCEDURE_BODY = "PROCEDURE P :\n  x = 1.\nEND PROCEDURE."
FUNCTION_BODY = "FUNCTION f RETURNS INTEGER ():\n  RETURN 1.\nEND FUNCTION."


class PreprocessorBetweenRoutinesTests(unittest.TestCase):
    def test_endif_before_header_is_accepted(self):
        source = "&IF DEFINED(X) &THEN\n  MESSAGE 'x'.\n&ENDIF\n\n" + PROCEDURE_BODY + "\n"
        self.assertEqual((PROCEDURE_BODY, "ok"), oracle_extraction(source, "P", "PROCEDURE"))
        self.assertEqual(PROCEDURE_BODY, extract_oracle_procedure(source, "P"))

    def test_analyze_markers_around_header_are_accepted(self):
        source = (
            "&ANALYZE-SUSPEND _UIB-CODE-BLOCK _PROCEDURE P C-Win _CODE\n"
            + PROCEDURE_BODY + "\n"
            + "&ANALYZE-RESUME\n"
        )
        self.assertEqual(PROCEDURE_BODY, extract_oracle_procedure(source, "P"))

    def test_analyze_markers_inside_body_are_accepted(self):
        source = (
            "PROCEDURE P :\n"
            "&ANALYZE-SUSPEND _QUERY-BLOCK BROWSE br-table\n"
            "  x = 1.\n"
            "&ANALYZE-RESUME\n"
            "END PROCEDURE.\n"
        )
        self.assertEqual(source.rstrip("\n"), extract_oracle_procedure(source, "P"))

    def test_scoped_define_between_routines_is_accepted(self):
        source = "&SCOPED-DEFINE X 1\n" + PROCEDURE_BODY + "\n"
        self.assertEqual(PROCEDURE_BODY, extract_oracle_procedure(source, "P"))

    def test_function_endif_before_header_is_accepted(self):
        source = "&IF DEFINED(X) &THEN\n  MESSAGE 'x'.\n&ENDIF\n" + FUNCTION_BODY + "\n"
        self.assertEqual(FUNCTION_BODY, extract_oracle_function(source, "f"))

    def test_function_analyze_markers_are_accepted(self):
        source = "&ANALYZE-SUSPEND _UIB-CODE-BLOCK _FUNCTION f C-Win _CODE\n" + FUNCTION_BODY + "\n&ANALYZE-RESUME\n"
        self.assertEqual(FUNCTION_BODY, extract_oracle_function(source, "f"))

    def test_procedure_without_preprocessor_is_unchanged(self):
        source = "PROCEDURE P: RETURN. END PROCEDURE.\nMESSAGE 'main'.\n"
        self.assertEqual("PROCEDURE P: RETURN. END PROCEDURE.", extract_oracle_procedure(source, "P"))

    def test_function_without_preprocessor_is_unchanged(self):
        self.assertEqual(FUNCTION_BODY, extract_oracle_function(FUNCTION_BODY, "f"))


class PreprocessorRefusalTests(unittest.TestCase):
    def test_conditional_inside_procedure_body_is_refused_with_reason(self):
        source = (
            "PROCEDURE P :\n"
            "&IF DEFINED(X) &THEN\n"
            "  x = 1.\n"
            "&ELSE\n"
            "  x = 2.\n"
            "&ENDIF\n"
            "END PROCEDURE.\n"
        )
        self.assertEqual((None, "preprocessor-conditional-in-body"), oracle_extraction(source, "P", "PROCEDURE"))
        self.assertIsNone(extract_oracle_procedure(source, "P"))

    def test_define_inside_procedure_body_is_refused_with_reason(self):
        source = "PROCEDURE P :\n&SCOPED-DEFINE Y 2\n  x = {&Y}.\nEND PROCEDURE.\n"
        self.assertEqual((None, "preprocessor-conditional-in-body"), oracle_extraction(source, "P", "PROCEDURE"))

    def test_conditional_inside_function_body_is_refused_with_reason(self):
        source = (
            "FUNCTION f RETURNS INTEGER ():\n"
            "&IF DEFINED(X) &THEN\n"
            "  RETURN 1.\n"
            "&ENDIF\n"
            "  RETURN 2.\n"
            "END FUNCTION.\n"
        )
        self.assertEqual((None, "preprocessor-conditional-in-body"), oracle_extraction(source, "f", "FUNCTION"))
        self.assertIsNone(extract_oracle_function(source, "f"))

    def test_header_inside_open_conditional_is_refused_with_reason(self):
        source = "&IF DEFINED(X) &THEN\n" + PROCEDURE_BODY + "\n&ENDIF\n"
        self.assertEqual((None, "definition-inside-conditional"), oracle_extraction(source, "P", "PROCEDURE"))

    def test_header_inside_else_branch_is_refused_with_reason(self):
        source = "&IF DEFINED(X) &THEN\n  MESSAGE 'a'.\n&ELSE\n" + PROCEDURE_BODY + "\n&ENDIF\n"
        self.assertEqual((None, "definition-inside-conditional"), oracle_extraction(source, "P", "PROCEDURE"))

    def test_function_header_inside_open_conditional_is_refused_with_reason(self):
        source = "&IF DEFINED(X) &THEN\n" + FUNCTION_BODY + "\n&ENDIF\n"
        self.assertEqual((None, "definition-inside-conditional"), oracle_extraction(source, "f", "FUNCTION"))

    def test_unbalanced_endif_before_header_is_refused_with_reason(self):
        source = "&ENDIF\n" + PROCEDURE_BODY + "\n"
        self.assertEqual((None, "unbalanced-conditional"), oracle_extraction(source, "P", "PROCEDURE"))

    def test_stray_else_before_header_is_refused_but_else_inside_if_is_accepted(self):
        stray = "&ELSE\n" + PROCEDURE_BODY + "\n"
        self.assertEqual((None, "unbalanced-conditional"), oracle_extraction(stray, "P", "PROCEDURE"))
        stray_elseif = "&ELSEIF DEFINED(X) &THEN\n" + FUNCTION_BODY + "\n"
        self.assertEqual((None, "unbalanced-conditional"), oracle_extraction(stray_elseif, "f", "FUNCTION"))
        balanced = "&IF DEFINED(X) &THEN\n  MESSAGE 'a'.\n&ELSE\n  MESSAGE 'b'.\n&ENDIF\n" + PROCEDURE_BODY + "\n"
        self.assertEqual((PROCEDURE_BODY, "ok"), oracle_extraction(balanced, "P", "PROCEDURE"))

    def test_nested_routine_header_is_refused_with_reason(self):
        source = "PROCEDURE P :\n  PROCEDURE Q :\n  END PROCEDURE.\nEND PROCEDURE.\n"
        self.assertEqual((None, "nested-routine-header"), oracle_extraction(source, "P", "PROCEDURE"))

    def test_inline_conditional_is_refused_for_the_whole_file(self):
        source = "PROCEDURE P: x = 1 &ENDIF y = 2. END PROCEDURE.\n"
        self.assertEqual((None, "inline-preprocessor-directive"), oracle_extraction(source, "P", "PROCEDURE"))

    def test_duplicate_header_under_conditional_is_still_refused(self):
        source = "&IF DEFINED(X) &THEN\n" + PROCEDURE_BODY + "\n&ENDIF\n" + PROCEDURE_BODY + "\n"
        self.assertIsNone(extract_oracle_procedure(source, "P"))


if __name__ == "__main__":
    unittest.main()
