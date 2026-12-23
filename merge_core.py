from dataclasses import dataclass
from io import StringIO
from pathlib import Path

from intelhex import IntelHex, IntelHexError


MAX_ADDRESS = 0xFFFFFFFF


class MergeError(ValueError):
    pass


@dataclass
class Firmware:
    path: Path
    image: IntelHex
    original_start: int


def parse_hex_number(value, name):
    try:
        number = int(value.strip(), 16)
    except ValueError:
        raise MergeError("{}必须是十六进制数。".format(name))
    if not 0 <= number <= MAX_ADDRESS:
        raise MergeError("{}必须在 0x00000000 到 0xFFFFFFFF 之间。".format(name))
    return number


def parse_size_limit(value, unit):
    multipliers = {"B": 1, "KB": 1024, "MB": 1024 * 1024}
    try:
        size = int(value.strip(), 10)
    except ValueError:
        raise MergeError("BIN 大小上限必须填写正整数。")
    if size <= 0:
        raise MergeError("BIN 大小上限必须大于 0。")
    if unit not in multipliers:
        raise MergeError("BIN 大小单位必须是 B、KB 或 MB。")
    return size * multipliers[unit]


def entry_address(entry):
    if entry is None:
        return None
    if "EIP" in entry:
        return entry["EIP"]
    return entry["CS"] * 16 + entry["IP"]


def relocate_entry(entry, delta):
    if entry is None:
        return None
    address = entry_address(entry) + delta
    if not 0 <= address <= MAX_ADDRESS:
        raise MergeError("重定位后的 HEX 入口地址超出 32 位范围。")
    if "EIP" in entry:
        return {"EIP": address}
    cs = min(address // 16, 0xFFFF)
    ip = address - cs * 16
    if ip > 0xFFFF:
        raise MergeError("重定位后的 HEX 段式入口地址无法表示。")
    return {"CS": cs, "IP": ip}


def load_firmware(path, address_text):
    path = Path(path)
    extension = path.suffix.lower()
    if extension not in (".hex", ".bin"):
        raise MergeError("仅支持 .hex 和 .bin 文件：{}".format(path))
    try:
        if extension == ".bin":
            address = parse_hex_number(address_text, "BIN 加载地址")
            data = path.read_bytes()
            if not data:
                raise MergeError("文件没有数据：{}".format(path))
            if address + len(data) - 1 > MAX_ADDRESS:
                raise MergeError("BIN 数据超出 32 位地址范围：{}".format(path))
            image = IntelHex()
            image.frombytes(data, offset=address)
        else:
            text = path.read_text(encoding="ascii")
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            if not lines or lines[-1].upper() != ":00000001FF":
                raise MergeError("HEX 缺少有效的结束记录或结束记录后有内容：{}".format(path))
            if any(line[0:1] == ":" and line[7:9].upper() == "01" for line in lines[:-1]):
                raise MergeError("HEX 结束记录后有内容：{}".format(path))
            image = IntelHex(StringIO("\n".join(lines) + "\n"))
    except (OSError, UnicodeError, IntelHexError) as exc:
        raise MergeError("读取文件失败 {}：{}".format(path, exc)) from exc
    if not len(image):
        raise MergeError("文件没有数据：{}".format(path))
    if image.maxaddr() > MAX_ADDRESS:
        raise MergeError("数据超出 32 位地址范围：{}".format(path))
    original_start = image.minaddr()
    if extension == ".hex" and address_text.strip():
        target = parse_hex_number(address_text, "HEX 重定位地址")
        delta = target - original_start
        if image.maxaddr() + delta > MAX_ADDRESS:
            raise MergeError("重定位后的 HEX 数据超出 32 位地址范围。")
        entry = relocate_entry(image.start_addr, delta)
        moved = IntelHex()
        for start, end in image.segments():
            moved.frombytes(image.tobinarray(start=start, end=end - 1), offset=start + delta)
        moved.start_addr = entry
        image = moved
    return Firmware(path, image, original_start)


def merge_firmware(boot, app):
    for a_start, a_end in boot.image.segments():
        for b_start, b_end in app.image.segments():
            start, end = max(a_start, b_start), min(a_end, b_end)
            if start < end:
                raise MergeError("Boot 和 APP 地址重叠：0x{:08X} - 0x{:08X}。".format(start, end - 1))
    a_entry, b_entry = boot.image.start_addr, app.image.start_addr
    if a_entry and b_entry and entry_address(a_entry) != entry_address(b_entry):
        raise MergeError("Boot 和 APP 的 HEX 入口地址冲突：0x{:08X} 和 0x{:08X}。".format(
            entry_address(a_entry), entry_address(b_entry)))
    result = IntelHex(boot.image)
    other = IntelHex(app.image)
    if a_entry and b_entry:
        other.start_addr = None
    result.merge(other)
    return result


def validate_output(path, inputs, image, fill, max_size):
    path = Path(path)
    if path.suffix.lower() not in (".hex", ".bin"):
        raise MergeError("输出文件扩展名必须是 .hex 或 .bin。")
    if any(path.resolve() == source.path.resolve() for source in inputs):
        raise MergeError("输出文件不能与输入文件相同。")
    for source in inputs:
        try:
            if path.exists() and path.samefile(source.path):
                raise MergeError("输出文件不能与输入文件相同。")
        except OSError as exc:
            raise MergeError("检查输出文件失败：{}".format(exc)) from exc
    if path.suffix.lower() == ".bin":
        if not 0 <= fill <= 0xFF:
            raise MergeError("填充值必须在 0x00 到 0xFF 之间。")
        if max_size <= 0:
            raise MergeError("BIN 大小上限必须大于 0。")
        size = image.maxaddr() - image.minaddr() + 1
        if size > max_size:
            raise MergeError("BIN 预计大小 {} 字节，超过上限 {} 字节。".format(size, max_size))


def save_output(path, image, fill, overwrite):
    path = Path(path)
    try:
        # Exclusive creation prevents an unconfirmed overwrite if the file appears later.
        with path.open("wb" if overwrite else "xb") as file:
            if path.suffix.lower() == ".bin":
                image.padding = fill
                file.write(image.tobinstr())
            else:
                with StringIO() as text:
                    image.write_hex_file(text, eolstyle="CRLF")
                    file.write(text.getvalue().encode("ascii"))
    except OSError as exc:
        raise MergeError("写入输出文件失败：{}".format(exc)) from exc
