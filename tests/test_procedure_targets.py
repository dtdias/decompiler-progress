import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from progress_decompiler.cli import main
from progress_decompiler.procedure_targets import extract_blocks


class ProcedureTargetTests(unittest.TestCase):
    def test_nested_comments_strings_and_simple_procedure(self):
        text = '''/* FIND database. /* RUN external. */ */
PROCEDURE simple:
  DEFINE VARIABLE x AS CHARACTER NO-UNDO.
  ASSIGN x = "END. FIND database.".
END PROCEDURE.
'''
        blocks = extract_blocks(text)
        self.assertEqual(len(blocks), 2)
        proc = blocks[1]
        self.assertEqual(proc["name"], "simple")
        self.assertEqual(proc["dependencies"], [])
        self.assertEqual(proc["statements"], 3)
        self.assertIn("ASSIGN", proc["constructs"])

    def test_forward_ignored_and_function_recognised(self):
        text = '''FUNCTION ignored RETURNS INTEGER () FORWARD.
FUNCTION actual RETURNS INTEGER ():
RETURN 1.
END FUNCTION.
'''
        blocks = extract_blocks(text)
        self.assertEqual([(x["kind"], x["name"]) for x in blocks], [("main", "<main>"), ("function", "actual")])
        self.assertEqual(blocks[1]["dependencies"], [])

    def test_temp_table_and_database(self):
        text = '''DEFINE TEMP-TABLE tt NO-UNDO FIELD x AS INTEGER.
PROCEDURE a:
FOR EACH tt:
END.
END PROCEDURE.
PROCEDURE b:
FIND customer.
END PROCEDURE.
'''
        blocks = extract_blocks(text)
        self.assertEqual(blocks[1]["dependencies"], [])
        self.assertTrue(any(x.startswith("database_or_unknown:customer") for x in blocks[2]["dependencies"]))

    def test_include_and_unresolved_global(self):
        blocks = extract_blocks("PROCEDURE x:\n{missing.i}\nASSIGN globalValue = 1.\nEND PROCEDURE.\n")
        deps = blocks[1]["dependencies"]
        self.assertIn("include_or_preprocessor_unresolved", deps)
        self.assertIn("unresolved_identifier:globalValue", deps)

    def test_multiline_function_parameter_and_nested_end(self):
        blocks = extract_blocks("FUNCTION f RETURNS INTEGER\n (INPUT n AS INTEGER):\nDO:\nASSIGN n = 1.\nEND.\nRETURN n.\nEND FUNCTION.\n")
        self.assertEqual(len(blocks), 2)
        self.assertEqual(blocks[1]["dependencies"], [])
        self.assertIn("RETURN", blocks[1]["constructs"])

    def test_output_inside_corpus_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "corpus"
            root.mkdir()
            with patch.object(sys, "argv", ["app", "--corpus", str(root), "--screen-procedure-targets", str(root / "out.json")]):
                with self.assertRaises(SystemExit):
                    main()
            self.assertFalse((root / "out.json").exists())
