import tempfile
import unittest
from pathlib import Path

from intelhex import IntelHex

from merge_core import (
    MergeError,
    load_firmware,
    merge_firmware,
    parse_size_limit,
    save_output,
    validate_output,
)


class MergeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def bin(self, name, data, address):
        path = self.directory / name
        path.write_bytes(data)
        return load_firmware(path, address)

    def hex(self, name, segments, entry=None, address=""):
        path = self.directory / name
        image = IntelHex()
        for start, data in segments:
            image.frombytes(data, offset=start)
        image.start_addr = entry
        image.write_hex_file(str(path))
        return load_firmware(path, address)

    def test_mixed_relocation_sparse_and_bin_fill(self):
        boot = self.bin("boot.bin", b"\x01\x02", "0x08000000")
        app = self.hex("app.hex", [(0x1000, b"\x03"), (0x1003, b"\x04")],
                       {"EIP": 0x1001}, "08000004")
        merged = merge_firmware(boot, app)
        self.assertEqual(app.image.start_addr, {"EIP": 0x08000005})
        self.assertEqual(app.image.segments(), [(0x08000004, 0x08000005), (0x08000007, 0x08000008)])
        output = self.directory / "result.bin"
        validate_output(output, (boot, app), merged, 0xAA, 8)
        save_output(output, merged, 0xAA, False)
        self.assertEqual(output.read_bytes(), b"\x01\x02\xaa\xaa\x03\xaa\xaa\x04")
        with self.assertRaisesRegex(MergeError, "超过上限"):
            validate_output(output, (boot, app), merged, 0xFF, 7)

    def test_sparse_hex_output_and_entry(self):
        boot = self.hex("boot.hex", [(0, b"\x11")], {"EIP": 1})
        app = self.bin("app.bin", b"\x22", "10000")
        merged = merge_firmware(boot, app)
        output = self.directory / "result.hex"
        validate_output(output, (boot, app), merged, 0xFF, 1)
        save_output(output, merged, 0xFF, False)
        saved = IntelHex(str(output))
        self.assertEqual(saved.segments(), [(0, 1), (0x10000, 0x10001)])
        self.assertEqual(saved.start_addr, {"EIP": 1})

    def test_overlap_even_identical_and_entry_conflict(self):
        boot = self.hex("boot.hex", [(0x1000, b"\x01\x02")], {"EIP": 0x1000})
        overlap = self.bin("overlap.bin", b"\x02", "1001")
        with self.assertRaisesRegex(MergeError, "00001001"):
            merge_firmware(boot, overlap)
        app = self.hex("app.hex", [(0x2000, b"\x03")], {"EIP": 0x2000})
        with self.assertRaisesRegex(MergeError, "入口地址冲突"):
            merge_firmware(boot, app)

    def test_segment_entry_relocation_and_same_entry(self):
        boot = self.hex("boot.hex", [(0x1000, b"\x01")], {"CS": 0x100, "IP": 3}, "2000")
        app = self.hex("app.hex", [(0x3000, b"\x02")], {"EIP": 0x2003})
        self.assertEqual(boot.image.start_addr, {"CS": 0x200, "IP": 3})
        self.assertEqual(merge_firmware(boot, app).start_addr, boot.image.start_addr)

    def test_reject_invalid_hex_empty_and_address_overflow(self):
        path = self.directory / "bad.hex"
        for data in (":0100000001FF\n:00000001FF\n", ":0100000001FE\n",
                     ":00000001FF\n:0100000001FE\n:00000001FF\n"):
            path.write_text(data, encoding="ascii")
            with self.subTest(data=data), self.assertRaises(MergeError):
                load_firmware(path, "")
        with self.assertRaisesRegex(MergeError, "没有数据"):
            self.bin("empty.bin", b"", "0")
        with self.assertRaisesRegex(MergeError, "超出"):
            self.bin("overflow.bin", b"\x01\x02", "FFFFFFFF")
        with self.assertRaisesRegex(MergeError, "超出"):
            self.hex("move.hex", [(0, b"\x01\x02")], address="FFFFFFFF")

    def test_output_protection_and_invalid_options(self):
        boot = self.bin("boot.bin", b"\x01", "0")
        app = self.bin("app.bin", b"\x02", "2")
        merged = merge_firmware(boot, app)
        with self.assertRaisesRegex(MergeError, "不能与输入"):
            validate_output(boot.path, (boot, app), merged, 0xFF, 3)
        output = self.directory / "out.bin"
        for fill, limit in ((256, 3), (0, 0)):
            with self.assertRaises(MergeError):
                validate_output(output, (boot, app), merged, fill, limit)
        output.write_bytes(b"existing")
        with self.assertRaises(MergeError):
            save_output(output, merged, 0xFF, False)
        self.assertEqual(output.read_bytes(), b"existing")
        save_output(output, merged, 0xFF, True)
        self.assertEqual(output.read_bytes(), b"\x01\xff\x02")

    def test_size_limit_units(self):
        self.assertEqual(parse_size_limit("3", "B"), 3)
        self.assertEqual(parse_size_limit("3", "KB"), 3 * 1024)
        self.assertEqual(parse_size_limit("2", "MB"), 2 * 1024 * 1024)
        for value, unit in (("", "KB"), ("0", "B"), ("-1", "MB"), ("1.5", "KB"), ("1", "GB")):
            with self.subTest(value=value, unit=unit), self.assertRaises(MergeError):
                parse_size_limit(value, unit)


if __name__ == "__main__":
    unittest.main()
