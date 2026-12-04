import unittest

from progress_decompiler.abl_format import AblFormatError, abl_signature, format_abl

RECOVERED = (
    "PROCEDURE pi-x:\n"
    "  DEFINE INPUT PARAMETER p-a AS CHARACTER NO-UNDO.\n"
    '  IF p-a = "THEN" THEN\n'
    "  DO:\n"
    "  RUN pi-y (INPUT p-a).\n"
    "  END.\n"
    "  ELSE\n"
    "  RETURN.\n"
    '  CASE ENTRY(1, p-a, "|"):\n'
    '  WHEN "a" THEN\n'
    "  ASSIGN v = 1.\n"
    "  OTHERWISE\n"
    "  DO:\n"
    "  RETURN.\n"
    "  END.\n"
    "  END CASE.\n"
    "END PROCEDURE."
)

EXPECTED = (
    "PROCEDURE pi-x:\n"
    "    DEFINE INPUT PARAMETER p-a AS CHARACTER NO-UNDO.\n"
    '    IF p-a = "THEN" THEN DO:\n'
    "        RUN pi-y (INPUT p-a).\n"
    "    END.\n"
    "    ELSE\n"
    "        RETURN.\n"
    '    CASE ENTRY(1, p-a, "|"):\n'
    '        WHEN "a" THEN\n'
    "            ASSIGN v = 1.\n"
    "        OTHERWISE DO:\n"
    "            RETURN.\n"
    "        END.\n"
    "    END CASE.\n"
    "END PROCEDURE."
)


class AblFormatTests(unittest.TestCase):
    def test_classic_indentation_and_joined_do_blocks(self) -> None:
        self.assertEqual(EXPECTED, format_abl(RECOVERED))

    def test_formatting_is_whitespace_only_and_keeps_literals(self) -> None:
        formatted = format_abl(RECOVERED)
        self.assertEqual(abl_signature(RECOVERED), abl_signature(formatted))
        self.assertEqual(('"THEN"', '"|"', '"a"'), abl_signature(formatted)[1])

    def test_doubled_quotes_and_keywords_inside_strings_are_not_structure(self) -> None:
        source = (
            "FUNCTION f RETURNS CHARACTER ():\n"
            '  RETURN "say ""END."" THEN DO:".\n'
            "END FUNCTION."
        )
        formatted = format_abl(source)
        self.assertEqual(
            "FUNCTION f RETURNS CHARACTER ():\n"
            '    RETURN "say ""END."" THEN DO:".\n'
            "END FUNCTION.",
            formatted,
        )
        self.assertEqual(abl_signature(source), abl_signature(formatted))

    def test_refuses_unmatched_closer_and_unclosed_block(self) -> None:
        with self.assertRaises(AblFormatError):
            format_abl("END CASE.")
        with self.assertRaises(AblFormatError):
            format_abl("PROCEDURE p:\n  RETURN.")

    def test_refuses_comments_and_unbalanced_strings(self) -> None:
        with self.assertRaises(AblFormatError):
            format_abl("RETURN. /* note */")
        with self.assertRaises(AblFormatError):
            format_abl('ASSIGN v = "open.')

    def test_refuses_when_without_case(self) -> None:
        with self.assertRaises(AblFormatError):
            format_abl('PROCEDURE p:\n  WHEN 1 THEN\n  RETURN.\nEND PROCEDURE.')


class ElseIfTests(unittest.TestCase):
    def test_else_if_then_statement_indents_its_child_like_if(self) -> None:
        source = "IF a THEN\nRETURN 1.\nELSE IF b THEN\nRETURN 2.\nELSE\nRETURN 3."
        expected = "IF a THEN\n    RETURN 1.\nELSE IF b THEN\n    RETURN 2.\nELSE\n    RETURN 3."
        formatted = format_abl(source)
        self.assertEqual(expected, formatted)
        self.assertEqual(abl_signature(source), abl_signature(formatted))

    def test_else_if_then_do_block_is_joined_and_closed(self) -> None:
        source = (
            "PROCEDURE p:\n"
            "  IF a THEN\n  DO:\n  RETURN 1.\n  END.\n"
            "  ELSE IF b THEN\n  DO:\n  RETURN 2.\n  END.\n"
            "  ELSE\n  RETURN 3.\n"
            "END PROCEDURE."
        )
        expected = (
            "PROCEDURE p:\n"
            "    IF a THEN DO:\n"
            "        RETURN 1.\n"
            "    END.\n"
            "    ELSE IF b THEN DO:\n"
            "        RETURN 2.\n"
            "    END.\n"
            "    ELSE\n"
            "        RETURN 3.\n"
            "END PROCEDURE."
        )
        formatted = format_abl(source)
        self.assertEqual(expected, formatted)
        self.assertEqual(abl_signature(source), abl_signature(formatted))


class RecoveredUnitsInPTests(unittest.TestCase):
    """The `.p` assembly applies the formatter; the frozen render is not involved."""

    def _report(self, abl: str) -> dict[str, object]:
        return {
            "r_code": "sample.r",
            "r_code_metadata": {"sha256": "ab" * 32, "size": 1, "text_evidence": []},
            "procedures": [],
            "functions": {"items": []},
            "procedure_reconstruction": {
                "rule_id": "function-decoder-test",
                "rule_sha256": "cd" * 32,
                "items": [{"status": "decoded", "name": "pi-x", "block_offset": 10, "abl": abl}],
            },
        }

    def test_recovered_procedure_is_classic_indented_in_the_p(self) -> None:
        from progress_decompiler.reconstruction import build_documentary_reconstruction

        reconstruction = build_documentary_reconstruction(self._report(RECOVERED))
        self.assertIn(EXPECTED, reconstruction.source.replace("\r\n", "\n"))
        self.assertEqual(1, reconstruction.metadata["abl_format"]["formatted_units"])
        self.assertEqual([], reconstruction.metadata["abl_format"]["refused_units"])
        self.assertNotIn("\n  RUN pi-y", reconstruction.source)

    def test_refused_unit_keeps_recovered_text_and_warns(self) -> None:
        from progress_decompiler.reconstruction import build_documentary_reconstruction

        abl = "PROCEDURE pi-x:\n  RETURN. /* kept */\nEND PROCEDURE."
        reconstruction = build_documentary_reconstruction(self._report(abl))
        self.assertIn("  RETURN. /* kept */", reconstruction.source)
        self.assertEqual(["pi-x"], reconstruction.metadata["abl_format"]["refused_units"])
        self.assertTrue(any("ABL indentation kept as recovered for procedure pi-x" in w for w in reconstruction.metadata["warnings"]))


if __name__ == "__main__":
    unittest.main()
