from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from progress_decompiler.config import AppConfig, load_config, save_config


class ConfigTests(unittest.TestCase):
    def test_defaults_use_windows_root_without_internal_corpus_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            installation = Path(temporary_directory) / "install"
            settings = AppConfig.defaults(installation)

        self.assertEqual(Path("C:\\"), settings.output_directory)
        self.assertEqual("cp850", settings.output_encoding)

    def test_config_round_trip_persists_user_paths_and_policy(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config_path = root / "AppData" / "ProgressRInspector" / "config.json"
            settings = replace(
                AppConfig.defaults(root / "install"),
                output_directory=root / "output",
                recursive_scan=False,
                conflict_policy="suffix",
            )

            save_config(settings, config_path)
            loaded = load_config(config_path, installation_directory=root / "other-install", persist_missing=False)

        self.assertEqual(settings, loaded.settings)
        self.assertEqual((), loaded.diagnostics)

    def test_missing_config_is_created_with_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config_path = root / "config.json"

            result = load_config(config_path, installation_directory=root / "install")

            self.assertTrue(config_path.is_file())
            self.assertIn("configuration file missing", result.diagnostics[0])

    def test_legacy_reference_path_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            payload = AppConfig.defaults().as_dict()
            payload["references_directory"] = str(root / "private-corpus")
            settings = AppConfig.from_dict(payload)

        self.assertNotIn("references_directory", settings.as_dict())

    def test_invalid_config_resets_to_defaults_without_silent_replacement(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config_path = root / "config.json"
            config_path.write_text("{invalid", encoding="utf-8")

            result = load_config(config_path, installation_directory=root / "install", persist_missing=False)

        self.assertEqual(Path("C:\\"), result.settings.output_directory)
        self.assertTrue(result.diagnostics)
