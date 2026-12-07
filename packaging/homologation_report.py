"""Validate the clean-Windows homologation report produced inside Windows Sandbox.

The report is evidence, so it is checked fail-closed: wrong schema, missing or
reordered steps, a status that disagrees with its steps, a Python interpreter on
PATH, or an installer hash that differs from the expected one all invalidate it.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

SCHEMA = "progress_r_inspector_homologation_v1"
SELF_TEST_SCHEMA = "progress_r_inspector_self_test_v1"
REQUIRED_STEPS = (
    "install",
    "executable_present",
    "self_test",
    "gui_launch",
    "uninstall",
    "app_directory_removed",
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _is_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_homologation(payload: object, *, expected_installer_sha256: str | None = None) -> list[str]:
    """Return every problem found; an empty list means the report is coherent."""
    if not isinstance(payload, dict):
        return ["report root must be a JSON object"]
    errors: list[str] = []

    if payload.get("schema") != SCHEMA:
        errors.append(f"schema must be {SCHEMA!r}")
    status = payload.get("status")
    if status not in {"pass", "fail"}:
        errors.append("status must be 'pass' or 'fail'")

    installer = payload.get("installer")
    installer_ok = False
    if not isinstance(installer, dict):
        errors.append("installer must be an object")
    else:
        digest = installer.get("sha256")
        if not _is_text(installer.get("name")):
            errors.append("installer.name must be a non-empty string")
        if not isinstance(digest, str) or not _SHA256.match(digest):
            errors.append("installer.sha256 must be 64 lowercase hex characters")
        else:
            installer_ok = True
            if expected_installer_sha256 is not None and digest != expected_installer_sha256.lower():
                installer_ok = False
                errors.append("installer.sha256 does not match the expected installer")

    environment = payload.get("environment")
    clean_environment = False
    if not isinstance(environment, dict):
        errors.append("environment must be an object")
    else:
        if not _is_text(environment.get("os")):
            errors.append("environment.os must be a non-empty string")
        python_on_path = environment.get("python_on_path")
        if not isinstance(python_on_path, bool):
            errors.append("environment.python_on_path must be a boolean")
        else:
            clean_environment = python_on_path is False

    steps = payload.get("steps")
    steps_pass = False
    if not isinstance(steps, list):
        errors.append("steps must be a list")
    else:
        names = [step.get("name") if isinstance(step, dict) else None for step in steps]
        if names != list(REQUIRED_STEPS):
            errors.append(f"steps must be exactly, in order: {', '.join(REQUIRED_STEPS)}")
        else:
            steps_pass = True
            for step in steps:
                if step.get("status") not in {"pass", "fail"}:
                    errors.append(f"step {step['name']!r} status must be 'pass' or 'fail'")
                    steps_pass = False
                elif step["status"] != "pass":
                    steps_pass = False
                if not isinstance(step.get("detail"), str):
                    errors.append(f"step {step['name']!r} detail must be a string")

    self_test = payload.get("self_test")
    self_test_ok = False
    if self_test is not None:
        if not isinstance(self_test, dict):
            errors.append("self_test must be an object or null")
        else:
            self_test_ok = (
                self_test.get("schema") == SELF_TEST_SCHEMA
                and self_test.get("status") == "pass"
                and self_test.get("source_encoding") == "cp850"
                and self_test.get("result_class") == "metadata"
                and isinstance(self_test.get("source_sha256"), str)
                and bool(_SHA256.match(self_test["source_sha256"]))
                and isinstance(self_test.get("text_candidates"), dict)
                and self_test["text_candidates"].get("encoding") == "cp850"
                and isinstance(self_test["text_candidates"].get("sha256"), str)
                and bool(_SHA256.match(self_test["text_candidates"]["sha256"]))
            )
            if not self_test_ok:
                errors.append("self_test is not a passing metadata-only CP850 self-test result")

    if status in {"pass", "fail"} and not errors:
        derived = "pass" if (installer_ok and clean_environment and steps_pass and self_test_ok) else "fail"
        if status != derived:
            errors.append(f"status {status!r} disagrees with the evidence (derived {derived!r})")
    return errors


def homologation_passed(payload: object, *, expected_installer_sha256: str | None = None) -> bool:
    return (
        not validate_homologation(payload, expected_installer_sha256=expected_installer_sha256)
        and isinstance(payload, dict)
        and payload.get("status") == "pass"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a Windows Sandbox homologation report.")
    parser.add_argument("report", type=Path)
    parser.add_argument("--installer-sha256")
    arguments = parser.parse_args()
    try:
        payload = json.loads(arguments.report.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"Homologation report unreadable: {error}", file=sys.stderr)
        return 1
    errors = validate_homologation(payload, expected_installer_sha256=arguments.installer_sha256)
    if errors:
        for error in errors:
            print(f"Homologation report invalid: {error}", file=sys.stderr)
        return 1
    if payload["status"] != "pass":
        failed = [step["name"] for step in payload["steps"] if step["status"] != "pass"]
        print(f"Homologation failed: {', '.join(failed) or 'environment or evidence'}", file=sys.stderr)
        return 1
    print("Homologation passed: clean Windows install, self-test, launch and uninstall verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
