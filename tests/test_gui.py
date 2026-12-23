import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tkinterdnd2 import TkinterDnD

from app import MergerApp


class GuiTests(unittest.TestCase):
    def setUp(self):
        self.settings_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.settings_directory.cleanup)

    def test_merge_and_errors_in_log(self):
        root = TkinterDnD.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        ui = MergerApp(root, Path(self.settings_directory.name) / "settings.json")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            boot, app, output = path / "boot.bin", path / "app.bin", path / "out.bin"
            boot.write_bytes(b"\x01")
            app.write_bytes(b"\x02")
            ui.drop_file(SimpleNamespace(data=root.tk.call("list", str(boot))), ui.boot_path)
            ui.app_path.set(str(app))
            ui.boot_addr.set("08000000")
            ui.app_addr.set("08000002")
            ui.output_path.set(str(output))
            ui.limit.set("3")
            ui.limit_unit.set("B")
            ui.merge()
            self.assertEqual(output.read_bytes(), b"\x01\xff\x02")
            self.assertEqual(ui.status.cget("text"), "✅ 合并成功")
            self.assertIn("BIN 加载起始地址：0x08000000", ui.log_box.get("1.0", "end"))
            ui.merge()
            self.assertTrue(ui.status.cget("text").startswith("❌ 合并失败："))
            self.assertIn("输出文件已存在", ui.log_box.get("1.0", "end"))
            ui.overwrite.set(True)
            ui.merge()
            self.assertEqual(ui.status.cget("text"), "✅ 合并成功")
            self.assertFalse(ui.overwrite.get())
            self.assertEqual(output.read_bytes(), b"\x01\xff\x02")

    def test_settings_restore_on_next_start_without_overwrite_confirmation(self):
        with tempfile.TemporaryDirectory() as directory:
            settings_file = Path(directory) / "settings.json"
            first_root = TkinterDnD.Tk()
            first_root.withdraw()
            first = MergerApp(first_root, settings_file)
            first.boot_path.set(r"C:\firmware\boot.bin")
            first.app_path.set(r"C:\firmware\app.hex")
            first.output_path.set(r"C:\firmware\merged.bin")
            first.boot_addr.set("08000000")
            first.app_addr.set("08006000")
            first.fill.set("AA")
            first.limit.set("16")
            first.limit_unit.set("MB")
            first.overwrite.set(True)
            first.close()

            second_root = TkinterDnD.Tk()
            second_root.withdraw()
            self.addCleanup(second_root.destroy)
            second = MergerApp(second_root, settings_file)
            self.assertEqual(second.boot_path.get(), r"C:\firmware\boot.bin")
            self.assertEqual(second.app_path.get(), r"C:\firmware\app.hex")
            self.assertEqual(second.output_path.get(), r"C:\firmware\merged.bin")
            self.assertEqual(second.boot_addr.get(), "08000000")
            self.assertEqual(second.app_addr.get(), "08006000")
            self.assertEqual(second.fill.get(), "AA")
            self.assertEqual(second.limit.get(), "16")
            self.assertEqual(second.limit_unit.get(), "MB")
            self.assertFalse(second.overwrite.get())


if __name__ == "__main__":
    unittest.main()
