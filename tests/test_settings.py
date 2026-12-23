import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from settings import SettingsError, default_settings_path, load_settings, save_settings


class SettingsTests(unittest.TestCase):
    def test_round_trip_excludes_unapproved_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config" / "settings.json"
            save_settings(path, {
                "boot_path": r"C:\boot.bin",
                "limit": "16",
                "limit_unit": "MB",
                "overwrite": "true",
            })
            loaded = load_settings(path)
            self.assertEqual(loaded["boot_path"], r"C:\boot.bin")
            self.assertEqual(loaded["limit"], "16")
            self.assertEqual(loaded["limit_unit"], "MB")
            self.assertNotIn("overwrite", loaded)

    def test_missing_and_invalid_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            self.assertEqual(load_settings(path), {})
            path.write_text("{invalid", encoding="utf-8")
            with self.assertRaisesRegex(SettingsError, "读取设置失败"):
                load_settings(path)
            path.write_text(json.dumps({"version": 99, "values": {}}), encoding="utf-8")
            with self.assertRaisesRegex(SettingsError, "版本"):
                load_settings(path)
            path.write_text(json.dumps({"version": 1, "values": {"limit_unit": "GB"}}), encoding="utf-8")
            with self.assertRaisesRegex(SettingsError, "单位"):
                load_settings(path)

    def test_invalid_write_reports_failure_and_windows_path(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            with self.assertRaisesRegex(SettingsError, "单位"):
                save_settings(path, {"limit_unit": "GB"})
            blocker = Path(directory) / "not_a_directory"
            blocker.write_text("file", encoding="utf-8")
            with self.assertRaises(SettingsError):
                save_settings(blocker / "settings.json", {})

        with patch.dict(os.environ, {"APPDATA": r"C:\Users\Example\AppData\Roaming"}):
            self.assertEqual(
                default_settings_path(),
                Path(r"C:\Users\Example\AppData\Roaming\FirmwareMerger\settings.json"),
            )


if __name__ == "__main__":
    unittest.main()
