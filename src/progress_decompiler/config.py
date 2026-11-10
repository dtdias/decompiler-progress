"""Persistent user configuration for the installed inspector."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path

from .encoding import write_bytes_atomically


CONFIG_DIRECTORY_NAME = "ProgressRInspector"
CONFIG_FILE_NAME = "config.json"
DEFAULT_OUTPUT_DIRECTORY = Path("C:\\")
DEFAULT_OUTPUT_ENCODING = "cp850"
DEFAULT_CONFLICT_POLICY = "fail"
DEFAULT_LINE_ENDING = "crlf"
LINE_ENDING_CHOICES = frozenset({"crlf", "lf"})


@dataclass(frozen=True)
class AppConfig:
    """Validated settings used by CLI and desktop runtime."""

    output_directory: Path
    recursive_scan: bool = True
    rcode_profile: str = "unknown"
    conflict_policy: str = DEFAULT_CONFLICT_POLICY
    openedge_executable: Path | None = None
    openedge_dlc: Path | None = None
    openedge_wrkdir: Path | None = None
    openedge_version: str = "unknown"
    output_encoding: str = DEFAULT_OUTPUT_ENCODING
    line_ending: str = DEFAULT_LINE_ENDING

    @classmethod
    def defaults(cls, installation_directory: Path | None = None) -> "AppConfig":
        del installation_directory
        return cls(
            output_directory=DEFAULT_OUTPUT_DIRECTORY,
        )

    def as_dict(self) -> dict[str, object]:
        value = asdict(self)
        value["output_directory"] = str(self.output_directory)
        value["openedge_executable"] = (
            str(self.openedge_executable) if self.openedge_executable is not None else None
        )
        value["openedge_dlc"] = str(self.openedge_dlc) if self.openedge_dlc is not None else None
        value["openedge_wrkdir"] = str(self.openedge_wrkdir) if self.openedge_wrkdir is not None else None
        return value

    @classmethod
    def from_dict(
        cls,
        value: object,
        *,
        installation_directory: Path | None = None,
    ) -> "AppConfig":
        if not isinstance(value, dict):
            raise ValueError("configuration root must be an object")
        defaults = cls.defaults(installation_directory)
        output_directory = _required_path(value, "output_directory")
        recursive_scan = _required_bool(value, "recursive_scan")
        rcode_profile = _required_string(value, "rcode_profile")
        conflict_policy = _required_string(value, "conflict_policy")
        if conflict_policy not in {"fail", "suffix"}:
            raise ValueError("conflict_policy must be fail or suffix")
        openedge_value = value.get("openedge_executable")
        if openedge_value is not None and (not isinstance(openedge_value, str) or not openedge_value.strip()):
            raise ValueError("openedge_executable must be a path or null")
        openedge_executable = Path(openedge_value).expanduser() if openedge_value else None
        openedge_dlc = _optional_path(value, "openedge_dlc")
        openedge_wrkdir = _optional_path(value, "openedge_wrkdir")
        openedge_version = _required_string(value, "openedge_version")
        output_encoding = _required_string(value, "output_encoding").casefold()
        if output_encoding != DEFAULT_OUTPUT_ENCODING:
            raise ValueError("output_encoding must be cp850")
        line_ending = _required_string(value, "line_ending").casefold()
        if line_ending not in LINE_ENDING_CHOICES:
            raise ValueError("line_ending must be crlf or lf")
        return cls(
            output_directory=output_directory,
            recursive_scan=recursive_scan,
            rcode_profile=rcode_profile,
            conflict_policy=conflict_policy,
            openedge_executable=openedge_executable,
            openedge_dlc=openedge_dlc,
            openedge_wrkdir=openedge_wrkdir,
            openedge_version=openedge_version,
            output_encoding=output_encoding,
            line_ending=line_ending,
        )


@dataclass(frozen=True)
class ConfigLoadResult:
    """Settings plus diagnostics needed by UI and CLI callers."""

    settings: AppConfig
    path: Path
    diagnostics: tuple[str, ...] = ()


def get_config_path() -> Path:
    """Return per-user Windows config path without writing it."""
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    return base / CONFIG_DIRECTORY_NAME / CONFIG_FILE_NAME


def load_config(
    path: Path | None = None,
    *,
    installation_directory: Path | None = None,
    persist_missing: bool = True,
) -> ConfigLoadResult:
    """Load validated config; invalid or missing data falls back to defaults."""
    config_path = (path or get_config_path()).expanduser()
    defaults = AppConfig.defaults(installation_directory)
    if not config_path.exists():
        diagnostics = ("configuration file missing; defaults used",)
        if persist_missing:
            try:
                save_config(defaults, config_path)
            except (OSError, ValueError) as error:
                diagnostics += (f"configuration defaults not persisted: {error}",)
        return ConfigLoadResult(defaults, config_path, diagnostics)
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
        settings = AppConfig.from_dict(raw, installation_directory=installation_directory)
        return ConfigLoadResult(settings, config_path)
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as error:
        diagnostics = (f"invalid configuration; defaults used: {error}",)
        if persist_missing:
            try:
                save_config(defaults, config_path)
            except (OSError, ValueError) as save_error:
                diagnostics += (f"configuration defaults not persisted: {save_error}",)
        return ConfigLoadResult(defaults, config_path, diagnostics)


def save_config(settings: AppConfig, path: Path | None = None) -> Path:
    """Persist validated settings as UTF-8 JSON using atomic replacement."""
    if settings.output_encoding.casefold() != DEFAULT_OUTPUT_ENCODING:
        raise ValueError("output_encoding must be cp850")
    if settings.line_ending.casefold() not in LINE_ENDING_CHOICES:
        raise ValueError("line_ending must be crlf or lf")
    config_path = (path or get_config_path()).expanduser()
    payload = (json.dumps(settings.as_dict(), indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    write_bytes_atomically(config_path, payload)
    return config_path


def _required_string(value: dict[object, object], key: str) -> str:
    item = value.get(key)
    if not isinstance(item, str) or not item.strip():
        raise ValueError(f"{key} must be a non-empty string")
    return item


def _required_bool(value: dict[object, object], key: str) -> bool:
    item = value.get(key)
    if not isinstance(item, bool):
        raise ValueError(f"{key} must be boolean")
    return item


def _required_path(value: dict[object, object], key: str) -> Path:
    item = value.get(key)
    if not isinstance(item, str) or not item.strip():
        raise ValueError(f"{key} must be a non-empty path")
    return Path(item).expanduser()


def _optional_path(value: dict[object, object], key: str) -> Path | None:
    item = value.get(key)
    if item is None:
        return None
    if not isinstance(item, str) or not item.strip():
        raise ValueError(f"{key} must be a path or null")
    return Path(item).expanduser()
