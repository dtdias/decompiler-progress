"""Build the Windows Sandbox configuration used for clean-machine homologation.

The sandbox gets no network, no clipboard/printer/audio/video redirection, the
input folder read-only, and only one writable folder for results. The input
folder may contain nothing but the three approved files, so the reference
corpus or any workspace content can never reach the sandbox.
"""

from __future__ import annotations

import argparse
from pathlib import Path, PureWindowsPath
import sys
from xml.sax.saxutils import escape

SANDBOX_INPUT = r"C:\Users\WDAGUtilityAccount\Desktop\hom-in"
SANDBOX_RESULT = r"C:\Users\WDAGUtilityAccount\Desktop\hom-out"
ALLOWED_INPUT_FILES = frozenset({"progress-r-inspector-setup.exe", "homologate.ps1", "sample.r"})
LOGON_SCRIPT = SANDBOX_INPUT + r"\homologate.ps1"


def assert_clean_input_directory(path: Path) -> None:
    """Reject an input folder with anything beyond the approved homologation files."""
    if not path.is_dir():
        raise ValueError(f"input directory missing: {path}")
    present = {entry.name for entry in path.iterdir()}
    unexpected = sorted(present - ALLOWED_INPUT_FILES)
    if unexpected:
        raise ValueError(f"input directory has unapproved entries: {', '.join(unexpected)}")
    missing = sorted(ALLOWED_INPUT_FILES - present)
    if missing:
        raise ValueError(f"input directory lacks required files: {', '.join(missing)}")
    for entry in path.iterdir():
        if not entry.is_file() or entry.is_symlink():
            raise ValueError(f"input entry must be a regular file: {entry.name}")


def _require_absolute(path: Path, label: str) -> str:
    text = str(path)
    if not PureWindowsPath(text).is_absolute():
        raise ValueError(f"{label} must be an absolute path: {text}")
    return text


def build_wsb(input_directory: Path, result_directory: Path, *, logon_command: bool = True) -> str:
    """Return the .wsb XML for one homologation run.

    With ``logon_command=False`` the sandbox only maps folders; the host starts the script with
    ``wsb exec`` and stops the VM with ``wsb stop`` (deterministic lifecycle).
    """
    host_input = _require_absolute(input_directory, "input directory")
    host_result = _require_absolute(result_directory, "result directory")
    assert_clean_input_directory(input_directory)
    if not result_directory.is_dir():
        raise ValueError(f"result directory missing: {result_directory}")
    if any(result_directory.iterdir()):
        raise ValueError(f"result directory must start empty: {result_directory}")
    if PureWindowsPath(host_input) == PureWindowsPath(host_result):
        raise ValueError("input and result directories must differ")

    command = f"powershell.exe -NoProfile -ExecutionPolicy Bypass -File {LOGON_SCRIPT} -Shutdown"
    logon = (
        "  <LogonCommand>\n"
        f"    <Command>{escape(command)}</Command>\n"
        "  </LogonCommand>\n"
        if logon_command
        else ""
    )
    return (
        "<Configuration>\n"
        "  <vGPU>Default</vGPU>\n"
        "  <Networking>Disable</Networking>\n"
        "  <AudioInput>Disable</AudioInput>\n"
        "  <VideoInput>Disable</VideoInput>\n"
        "  <PrinterRedirection>Disable</PrinterRedirection>\n"
        "  <ClipboardRedirection>Disable</ClipboardRedirection>\n"
        "  <MappedFolders>\n"
        "    <MappedFolder>\n"
        f"      <HostFolder>{escape(host_input)}</HostFolder>\n"
        f"      <SandboxFolder>{escape(SANDBOX_INPUT)}</SandboxFolder>\n"
        "      <ReadOnly>true</ReadOnly>\n"
        "    </MappedFolder>\n"
        "    <MappedFolder>\n"
        f"      <HostFolder>{escape(host_result)}</HostFolder>\n"
        f"      <SandboxFolder>{escape(SANDBOX_RESULT)}</SandboxFolder>\n"
        "      <ReadOnly>false</ReadOnly>\n"
        "    </MappedFolder>\n"
        "  </MappedFolders>\n"
        f"{logon}"
        "</Configuration>\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Write the Windows Sandbox homologation .wsb file.")
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--no-logon-command", action="store_true", help="map folders only; the host runs the script")
    arguments = parser.parse_args()
    try:
        text = build_wsb(
            arguments.input_dir.resolve(),
            arguments.result_dir.resolve(),
            logon_command=not arguments.no_logon_command,
        )
        if arguments.output.exists():
            raise ValueError(f"output already exists: {arguments.output}")
        arguments.output.write_text(text, encoding="utf-8")
    except (OSError, ValueError) as error:
        print(f"Sandbox configuration failed: {error}", file=sys.stderr)
        return 1
    print(f"Sandbox configuration written: {arguments.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
