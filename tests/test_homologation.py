import copy
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"
SANDBOX = PACKAGING / "sandbox"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, PACKAGING / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


report_module = _load("homologation_report")
config_module = _load("sandbox_config")

DIGEST = "ab" * 32
SOURCE_DIGEST = "cd" * 32


def passing_report() -> dict:
    return {
        "schema": report_module.SCHEMA,
        "status": "pass",
        "installer": {"name": "progress-r-inspector-setup.exe", "sha256": DIGEST},
        "environment": {"os": "Windows 10 Enterprise build 19045", "user": "WDAGUtilityAccount", "python_on_path": False},
        "steps": [{"name": name, "status": "pass", "detail": "ok"} for name in report_module.REQUIRED_STEPS],
        "self_test": {
            "schema": report_module.SELF_TEST_SCHEMA,
            "status": "pass",
            "source_encoding": "cp850",
            "result_class": "metadata",
            "source_sha256": SOURCE_DIGEST,
            "text_candidates": {"path": "sample.textos.txt", "sha256": SOURCE_DIGEST, "count": 2, "encoding": "cp850"},
        },
    }


class HomologationReportTests(unittest.TestCase):
    def test_coherent_passing_report_is_valid_and_passes(self) -> None:
        payload = passing_report()
        self.assertEqual([], report_module.validate_homologation(payload, expected_installer_sha256=DIGEST))
        self.assertTrue(report_module.homologation_passed(payload, expected_installer_sha256=DIGEST))

    def test_malformed_roots_and_schema_are_rejected(self) -> None:
        self.assertTrue(report_module.validate_homologation([]))
        self.assertTrue(report_module.validate_homologation(None))
        payload = passing_report()
        payload["schema"] = "other"
        self.assertIn("schema must be", "".join(report_module.validate_homologation(payload)))

    def test_missing_extra_or_reordered_steps_are_rejected(self) -> None:
        missing = passing_report()
        missing["steps"].pop()
        extra = passing_report()
        extra["steps"].append({"name": "bonus", "status": "pass", "detail": ""})
        reordered = passing_report()
        reordered["steps"].reverse()
        for payload in (missing, extra, reordered):
            self.assertIn("steps must be exactly", "".join(report_module.validate_homologation(payload)))
            self.assertFalse(report_module.homologation_passed(payload))

    def test_status_must_follow_the_evidence(self) -> None:
        claimed_pass = passing_report()
        claimed_pass["steps"][3]["status"] = "fail"
        self.assertIn("disagrees with the evidence", "".join(report_module.validate_homologation(claimed_pass)))

        claimed_fail = passing_report()
        claimed_fail["status"] = "fail"
        self.assertIn("disagrees with the evidence", "".join(report_module.validate_homologation(claimed_fail)))

    def test_honest_failure_is_valid_but_does_not_pass(self) -> None:
        payload = passing_report()
        payload["status"] = "fail"
        payload["steps"][4] = {"name": "uninstall", "status": "fail", "detail": "uninstaller not found"}
        self.assertEqual([], report_module.validate_homologation(payload))
        self.assertFalse(report_module.homologation_passed(payload))

    def test_python_on_path_blocks_a_clean_machine_claim(self) -> None:
        payload = passing_report()
        payload["environment"]["python_on_path"] = True
        self.assertIn("disagrees with the evidence", "".join(report_module.validate_homologation(payload)))
        payload["status"] = "fail"
        self.assertEqual([], report_module.validate_homologation(payload))
        self.assertFalse(report_module.homologation_passed(payload))

    def test_installer_hash_must_be_hex_and_match_expected(self) -> None:
        payload = passing_report()
        self.assertTrue(report_module.validate_homologation(payload, expected_installer_sha256="00" * 32))
        payload["installer"]["sha256"] = "XYZ"
        self.assertIn("64 lowercase hex", "".join(report_module.validate_homologation(payload)))
        payload["installer"]["sha256"] = None
        self.assertTrue(report_module.validate_homologation(payload))

    def test_self_test_must_be_a_passing_metadata_cp850_result(self) -> None:
        for field, value in (
            ("schema", "other"),
            ("status", "fail"),
            ("source_encoding", "utf-8"),
            ("result_class", "compilable"),
            ("source_sha256", "short"),
        ):
            payload = passing_report()
            payload["self_test"][field] = value
            self.assertIn("not a passing metadata-only CP850", "".join(report_module.validate_homologation(payload)), field)
        for field, value in (("text_candidates", None), ("text_candidates", {"encoding": "cp850", "sha256": "short"})):
            payload = passing_report()
            payload["self_test"][field] = value
            self.assertIn("not a passing metadata-only CP850", "".join(report_module.validate_homologation(payload)), field)
        absent = passing_report()
        absent["self_test"] = None
        self.assertIn("disagrees with the evidence", "".join(report_module.validate_homologation(absent)))

    def test_cli_exit_codes(self) -> None:
        script = str(PACKAGING / "homologation_report.py")
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            good = root / "good.json"
            good.write_text(json.dumps(passing_report()), encoding="utf-8")
            failed = passing_report()
            failed["status"] = "fail"
            failed["steps"][0]["status"] = "fail"
            bad = root / "failed.json"
            bad.write_text(json.dumps(failed), encoding="utf-8")
            broken = root / "broken.json"
            broken.write_text("{", encoding="utf-8")

            def run(*args: str) -> subprocess.CompletedProcess:
                return subprocess.run([sys.executable, "-I", script, *args], capture_output=True, text=True)

            self.assertEqual(0, run(str(good), "--installer-sha256", DIGEST).returncode)
            self.assertEqual(1, run(str(good), "--installer-sha256", "00" * 32).returncode)
            result = run(str(bad))
            self.assertEqual(1, result.returncode)
            self.assertIn("install", result.stderr)
            self.assertEqual(1, run(str(broken)).returncode)
            self.assertEqual(1, run(str(root / "absent.json")).returncode)


class SandboxConfigTests(unittest.TestCase):
    def _stage(self, root: Path) -> tuple[Path, Path]:
        input_directory = root / "input"
        result_directory = root / "result"
        input_directory.mkdir()
        result_directory.mkdir()
        for name in config_module.ALLOWED_INPUT_FILES:
            (input_directory / name).write_bytes(b"x")
        return input_directory, result_directory

    def test_configuration_disables_network_and_maps_input_read_only(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            input_directory, result_directory = self._stage(Path(temporary_directory))
            tree = ET.fromstring(config_module.build_wsb(input_directory, result_directory))

            self.assertEqual("Disable", tree.findtext("Networking"))
            for tag in ("AudioInput", "VideoInput", "PrinterRedirection", "ClipboardRedirection"):
                self.assertEqual("Disable", tree.findtext(tag), tag)
            folders = {
                folder.findtext("SandboxFolder"): (folder.findtext("HostFolder"), folder.findtext("ReadOnly"))
                for folder in tree.iter("MappedFolder")
            }
            self.assertEqual((str(input_directory), "true"), folders[config_module.SANDBOX_INPUT])
            self.assertEqual((str(result_directory), "false"), folders[config_module.SANDBOX_RESULT])
            self.assertEqual(2, len(folders))
            command = tree.findtext("LogonCommand/Command")
            self.assertIn("-File " + config_module.LOGON_SCRIPT, command)
            self.assertTrue(command.endswith("-Shutdown"))

    def test_wsb_driven_configuration_has_no_logon_command_but_keeps_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            input_directory, result_directory = self._stage(Path(temporary_directory))
            tree = ET.fromstring(config_module.build_wsb(input_directory, result_directory, logon_command=False))

            self.assertIsNone(tree.find("LogonCommand"))
            self.assertEqual("Disable", tree.findtext("Networking"))
            read_only = {f.findtext("SandboxFolder"): f.findtext("ReadOnly") for f in tree.iter("MappedFolder")}
            self.assertEqual("true", read_only[config_module.SANDBOX_INPUT])
            self.assertEqual("false", read_only[config_module.SANDBOX_RESULT])

    def test_input_directory_rejects_unapproved_or_missing_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            input_directory, result_directory = self._stage(Path(temporary_directory))
            (input_directory / "referencias.r").write_bytes(b"corpus")
            with self.assertRaisesRegex(ValueError, "unapproved entries: referencias.r"):
                config_module.build_wsb(input_directory, result_directory)
            (input_directory / "referencias.r").unlink()
            (input_directory / "sample.r").unlink()
            with self.assertRaisesRegex(ValueError, "lacks required files: sample.r"):
                config_module.build_wsb(input_directory, result_directory)

    def test_input_directory_rejects_nested_directories(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            input_directory, result_directory = self._stage(Path(temporary_directory))
            (input_directory / "sample.r").unlink()
            (input_directory / "sample.r").mkdir()
            with self.assertRaisesRegex(ValueError, "regular file"):
                config_module.build_wsb(input_directory, result_directory)

    def test_result_directory_must_be_empty_distinct_and_absolute(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            input_directory, result_directory = self._stage(Path(temporary_directory))
            (result_directory / "old.json").write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "must start empty"):
                config_module.build_wsb(input_directory, result_directory)
            (result_directory / "old.json").unlink()
            with self.assertRaisesRegex(ValueError, "absolute"):
                config_module.build_wsb(Path("relative"), result_directory)
            with self.assertRaisesRegex(ValueError, "result directory missing"):
                config_module.build_wsb(input_directory, result_directory / "absent")

    def test_host_paths_are_xml_escaped(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory) / "a&b"
            root.mkdir()
            input_directory, result_directory = self._stage(root)
            text = config_module.build_wsb(input_directory, result_directory)
            self.assertIn("a&amp;b", text)
            ET.fromstring(text)

    def test_cli_refuses_to_overwrite_an_existing_configuration(self) -> None:
        script = str(PACKAGING / "sandbox_config.py")
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            input_directory, result_directory = self._stage(root)
            output = root / "run.wsb"
            args = [sys.executable, "-I", script, "--input-dir", str(input_directory),
                    "--result-dir", str(result_directory), "--output", str(output)]
            self.assertEqual(0, subprocess.run(args, capture_output=True, text=True).returncode)
            self.assertTrue(output.is_file())
            second = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(1, second.returncode)
            self.assertIn("output already exists", second.stderr)


class SandboxScriptContractTests(unittest.TestCase):
    def test_in_sandbox_steps_match_the_report_contract_in_order(self) -> None:
        text = (SANDBOX / "homologate.ps1").read_text(encoding="utf-8")
        names = tuple(re.findall(r'^\s*Add-Step "([a-z_]+)"', text, flags=re.MULTILINE))
        self.assertEqual(report_module.REQUIRED_STEPS, names)
        fallback = tuple(re.findall(r'foreach \(\$name in ([^)]*)\)', text))
        listed = tuple(re.findall(r'"([a-z_]+)"', fallback[0])) if fallback else ()
        self.assertEqual(report_module.REQUIRED_STEPS, listed)

    def test_in_sandbox_script_never_waits_without_a_timeout(self) -> None:
        text = (SANDBOX / "homologate.ps1").read_text(encoding="utf-8")
        code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
        self.assertNotRegex(code, r"Start-Process[^\n]*-Wait\b")
        self.assertIn("WaitForExit(", code)
        self.assertIn("taskkill.exe", code)
        for limit in ("180", "120"):
            self.assertIn(f" {limit}\n", code + "\n")

    def test_in_sandbox_script_serializes_steps_as_an_array_not_a_wrapped_list(self) -> None:
        # Regression: on Windows PowerShell 5.1, `@($List)` makes ConvertTo-Json throw
        # "Argument types do not match", so homologation.json was never written.
        text = (SANDBOX / "homologate.ps1").read_text(encoding="utf-8")
        code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
        self.assertIn("$Steps.ToArray()", code)
        self.assertNotIn("@($Steps)", code)

    def test_in_sandbox_script_logs_progress_and_always_writes_the_report(self) -> None:
        text = (SANDBOX / "homologate.ps1").read_text(encoding="utf-8")
        self.assertIn("homologation.progress.log", text)
        self.assertIn('Log "step ${Name}: start"', text)
        finally_index = text.index("} finally {")
        self.assertGreater(text.index('"homologation.json"'), finally_index)
        self.assertGreater(text.index("Stop-Computer"), finally_index)
        self.assertIn('detail = "not executed"', text)

    def test_in_sandbox_script_runs_the_real_install_self_test_and_uninstall(self) -> None:
        text = (SANDBOX / "homologate.ps1").read_text(encoding="utf-8")
        for fragment in ("/VERYSILENT", "/SUPPRESSMSGBOXES", "--self-test", "unins*.exe",
                         "python_on_path", "progress_r_inspector_homologation_v1", "Stop-Computer"):
            self.assertIn(fragment, text)
        self.assertIn(report_module.SCHEMA, text)

    def test_host_script_stages_only_approved_inputs_and_never_the_corpus(self) -> None:
        text = (SANDBOX / "Invoke-Homologation.ps1").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"Copy-Item[^\n]*referencias")
        self.assertNotRegex(text, r"Get-ChildItem[^\n]*referencias")
        self.assertIn("sandbox_config.py", text)
        self.assertIn("homologation_report.py", text)
        self.assertIn("--installer-sha256", text)

    def test_host_script_always_stops_the_vm_and_bounds_every_wsb_call(self) -> None:
        text = (SANDBOX / "Invoke-Homologation.ps1").read_text(encoding="utf-8")
        code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
        self.assertIn("--no-logon-command", code)
        finally_index = code.index("} finally {")
        self.assertGreater(code.index("stop --id"), finally_index)
        self.assertNotRegex(code, r"Start-Process[^\n]*-Wait\b")
        self.assertIn("WaitForExit(", code)
        self.assertIn("-r ExistingLogin", code)
        self.assertIn("connect --id", code)

    def test_release_build_syntax_checks_every_packaging_script(self) -> None:
        text = (PACKAGING / "build_release.ps1").read_text(encoding="utf-8")
        self.assertIn("[System.Management.Automation.Language.Parser]::ParseFile", text)
        self.assertIn('packaging\\sandbox', text)
        self.assertIn("$PSCommandPath", text)
        self.assertLess(text.index("ParseFile"), text.index("PyInstaller"))

    @unittest.skipUnless(
        os.environ.get("PROGRESS_R_TEST_POWERSHELL") == "1" and shutil.which("powershell"),
        "opt-in (PROGRESS_R_TEST_POWERSHELL=1): spawning powershell from the suite made unrelated temp "
        "cleanups flaky on this host; build_release.ps1 syntax-checks these scripts on every release build",
    )
    def test_scripts_parse_without_syntax_errors(self) -> None:
        for script in ("homologate.ps1", "Invoke-Homologation.ps1"):
            command = (
                "$e=$null;$t=$null;"
                f"[void][System.Management.Automation.Language.Parser]::ParseFile('{SANDBOX / script}',[ref]$t,[ref]$e);"
                "if($e.Count){$e|ForEach-Object{$_.Message};exit 1}"
            )
            result = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                capture_output=True, text=True,
            )
            self.assertEqual(0, result.returncode, f"{script}: {result.stdout}{result.stderr}")


if __name__ == "__main__":
    unittest.main()
