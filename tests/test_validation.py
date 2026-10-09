from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest

from progress_decompiler.samples import write_controlled_samples
from progress_decompiler.validation import CompilerConfigurationError, load_compiler_config, validate_controlled_samples


FAKE_COMPILER = (
    "from pathlib import Path; import re, sys; "
    "name = re.search(rb'PROCEDURE\\s+([A-Za-z0-9_-]+)', Path(sys.argv[1]).read_bytes()).group(1); "
    "Path(sys.argv[2]).write_bytes(b'\\x00PROC ' + name + b' \\x00')"
)


class ValidationTests(unittest.TestCase):
    def test_config_rejects_unknown_placeholders(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            config_path = Path(temporary_directory) / "compiler.json"
            config_path.write_text(json.dumps({"executable": sys.executable, "arguments": ["{unknown}"]}), encoding="utf-8")

            with self.assertRaises(CompilerConfigurationError):
                load_compiler_config(config_path)

    def test_validation_isolates_inputs_and_records_marker_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source_directory = root / "sources"
            write_controlled_samples(source_directory)
            source = source_directory / "02_assign.p"
            original_hash = sha256(source.read_bytes()).hexdigest()
            config_path = root / "compiler.json"
            config_path.write_text(
                json.dumps(
                    {
                        "executable": sys.executable,
                        "arguments": ["-c", FAKE_COMPILER, "{source}", "{output}"],
                        "timeout_seconds": 10,
                    }
                ),
                encoding="utf-8",
            )

            results = validate_controlled_samples(source_directory, config_path)
            final_hash = sha256(source.read_bytes()).hexdigest()

        self.assertTrue(all(result["status"] == "structural_marker_verified" for result in results))
        self.assertEqual("nul_proc_marker_v1", results[1]["evidence"]["rule"])
        self.assertEqual(original_hash, final_hash)
