"""Persistent user configuration and installation-relative defaults."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import sys

from .encoding import write_bytes_atomically


CONFIG_DIRECTORY_NAME = "ProgressRInspector"
CONFIG_FILE_NAME = "config.json"
DEFAULT_OUTPUT_DIRECTORY = Path("C:\\")
DEFAULT_OUTPUT_ENCODING = "cp850"
DEFAULT_CONFLICT_POLICY = "fail"


@dataclass(frozen=True)
class AppConfig:
    """Validated settings used by CLI and desktop runtime."""

    output_directory: Path
    references_directory: Path
    recursive_scan: bool = True
    rcode_profile: str = "unknown"
    conflict_policy: str = DEFAULT_CONFLICT_POLICY
    openedge_executable: Path | None = None
    openedge_version: str = "unknown"
    output_encoding: str = DEFAULT_OUTPUT_ENCODING

    @classmethod
    def defaults(cls, installation_directory: Path | None = None) -> "AppConfig":
        installation = installation_directory or get_installation_directory()
        return cls(
            output_directory=DEFAULT_OUTPUT_DIRECTORY,
            references_directory=installation / "referencias",
        )

    def as_dict(self) -> dict[str, object]:
        value = asdict(self)
        value["output_directory"] = str(self.output_directory)
        value["references_directory"] = str(self.references_directory)
        value["openedge_executable"] = (
            str(self.openedge_executable) if self.openedge_executable is not None else None
        )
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
        references_directory = _required_path(value, "references_directory")
        recursive_scan = _required_bool(value, "recursive_scan")
        rcode_profile = _required_string(value, "rcode_profile")
        conflict_policy = _required_string(value, "conflict_policy")
        if conflict_policy not in {"fail", "suffix"}:
            raise ValueError("conflict_policy must be fail or suffix")
        openedge_value = value.get("openedge_executable")
        if openedge_value is not None and (not isinstance(openedge_value, str) or not openedge_value.strip()):
            raise ValueError("openedge_executable must be a path or null")
        openedge_executable = Path(openedge_value).expanduser() if openedge_value else None
        openedge_version = _required_string(value, "openedge_version")
        output_encoding = _required_string(value, "output_encoding").casefold()
        if output_encoding != DEFAULT_OUTPUT_ENCODING:
            raise ValueError("output_encoding must be cp850")
        return cls(
            output_directory=output_directory,
            references_directory=references_directory,
            recursive_scan=recursive_scan,
            rcode_profile=rcode_profile,
            conflict_policy=conflict_policy,
            openedge_executable=openedge_executable,
            openedge_version=openedge_version,
            output_encoding=output_encoding,
        )


@dataclass(frozen=True)
class ConfigLoadResult:
    """Settings plus diagnostics needed by UI and CLI callers."""

    settings: AppConfig
    path: Path
    diagnostics: tuple[str, ...] = ()


def get_installation_directory(executable: Path | None = None) -> Path:
    """Resolve packaged executable directory, or repository root in development."""
    if executable is not None:
        return executable.expanduser().resolve().parent
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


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
