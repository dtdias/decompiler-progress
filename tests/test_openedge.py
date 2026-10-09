import json
from pathlib import Path
import sys
import tempfile
import unittest

from progress_decompiler.openedge import (
    OpenEdgeConfig,
    OpenEdgeConfigurationError,
    run_openedge_experiments,
    run_stability_experiments,
)


FAKE_COMPILER = (
    "import pathlib,sys; "
    "p=sys.argv[sys.argv.index('-param')+1].split('|'); "
    "source=pathlib.Path(p[0]).read_bytes(); out=pathlib.Path(p[1]); out.mkdir(); "
    "name=source.split(b'PROCEDURE ')[1].split(b':')[0]; "
    "(out/(pathlib.Path(p[0]).stem+'.r')).write_bytes(b'\\x00PROC '+name+b' 1,,\\x00'); "
    "pathlib.Path(p[2]).write_text('ERROR=NO\\n',encoding='cp850')"
)


class OpenEdgeExperimentTests(unittest.TestCase):
    def test_config_rejects_missing_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            with self.assertRaises(OpenEdgeConfigurationError):
                run_openedge_experiments(
                    root / "samples",
                    OpenEdgeConfig(root / "missing.exe", root, root),
                )

    def test_fake_compiler_runs_pairs_twice_and_keeps_metadata_claim(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            fake = root / "fake.exe"
            fake.write_bytes(b"fake")
            config = OpenEdgeConfig(Path(sys.executable), root, root, timeout_seconds=10)
            config_file = root / "fake-config.json"
            config_file.write_text(json.dumps({"args": FAKE_COMPILER}), encoding="utf-8")

            original = __import__("progress_decompiler.openedge", fromlist=["_compile_one"])._compile_one
            def fake_compile(source, driver, config, workdir):
                output = workdir / "rcode"
                output.mkdir(exist_ok=True)
                r_code = output / f"{source.stem}.r"
                name = source.read_bytes().split(b"PROCEDURE ", 1)[1].split(b":", 1)[0]
                r_code.write_bytes(b"\x00PROC " + name + b" 1,,\x00")
                return {
                    "status": "compiled",
                    "return_code": 0,
                    "stdout": "",
                    "stderr": "",
                    "source": source.name,
                    "r_code": r_code,
                    "r_code_size": r_code.stat().st_size,
                    "r_code_sha256": __import__("hashlib").sha256(r_code.read_bytes()).hexdigest(),
                    "procedures": [name.decode("ascii")],
                }
            module = __import__("progress_decompiler.openedge", fromlist=["_compile_one"])
            module._compile_one = fake_compile
            try:
                report = run_openedge_experiments(root / "samples", config)
            finally:
                module._compile_one = original

        self.assertEqual("metadata", report["result_class"])
        self.assertEqual(3, len(report["experiments"]))
        self.assertTrue(all(item["baseline_repeatability"]["deterministic"] for item in report["experiments"]))

    def test_stability_runner_records_batches_without_opcode_claim(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            fake = root / "fake.exe"
            fake.write_bytes(b"fake")
            config = OpenEdgeConfig(Path(sys.executable), root, root, timeout_seconds=10)

            module = __import__("progress_decompiler.openedge", fromlist=["_compile_one"])
            original = module._compile_one

            def fake_compile(source, driver, config, workdir):
                output = workdir / "rcode"
                output.mkdir(exist_ok=True)
                r_code = output / "program.r"
                source_bytes = source.read_bytes()
                value = b"102" if b"102" in source_bytes else b"101"
                data = b"HEAD" + value + b"\x00PROC StabilityProbe 1,,\x00TAIL"
                r_code.write_bytes(data)
                return {
                    "status": "compiled",
                    "return_code": 0,
                    "stdout": "",
                    "stderr": "",
                    "source": source.name,
                    "r_code": r_code,
                    "r_code_size": len(data),
                    "r_code_sha256": __import__("hashlib").sha256(data).hexdigest(),
                    "procedures": ["StabilityProbe"],
                }

            module._compile_one = fake_compile
            try:
                report = run_stability_experiments(root / "samples", config, repeats=3, batches=1)
            finally:
                module._compile_one = original

        self.assertEqual("metadata", report["result_class"])
        self.assertEqual(12, len(report["runs"]))
        self.assertIn("no opcode", report["claim"])
        self.assertEqual("no-observations", report["cases"]["assign_b_513"]["status"])
        self.assertTrue(all(item["source"] == "program.p" for item in report["runs"]))
        self.assertTrue(all(item["role"] != "holdout" for item in report["case_deltas"]))
