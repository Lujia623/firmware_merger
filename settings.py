import json
import os
import tempfile
from pathlib import Path


SETTINGS_VERSION = 1
SETTING_KEYS = (
    "boot_path",
    "app_path",
    "output_path",
    "boot_addr",
    "app_addr",
    "fill",
    "limit",
    "limit_unit",
)


class SettingsError(ValueError):
    pass


def default_settings_path():
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "FirmwareMerger" / "settings.json"
    return Path.home() / "AppData" / "Roaming" / "FirmwareMerger" / "settings.json"


def load_settings(path):
    path = Path(path)
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SettingsError("读取设置失败：{}".format(exc)) from exc
    if not isinstance(data, dict) or data.get("version") != SETTINGS_VERSION:
        raise SettingsError("设置文件格式无效或版本不受支持。")
    values = data.get("values")
    if not isinstance(values, dict):
        raise SettingsError("设置文件缺少有效的参数内容。")
    result = {}
    for key in SETTING_KEYS:
        value = values.get(key, "")
        if not isinstance(value, str):
            raise SettingsError("设置项 {} 必须是文本。".format(key))
        result[key] = value
    if result["limit_unit"] not in ("B", "KB", "MB"):
        raise SettingsError("设置文件中的 BIN 大小单位无效。")
    return result


def save_settings(path, values):
    path = Path(path)
    settings = {}
    for key in SETTING_KEYS:
        value = values.get(key, "")
        if not isinstance(value, str):
            raise SettingsError("设置项 {} 必须是文本。".format(key))
        settings[key] = value
    if settings["limit_unit"] not in ("B", "KB", "MB"):
        raise SettingsError("BIN 大小单位必须是 B、KB 或 MB。")

    temporary_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=str(path.parent),
            prefix=path.name + ".", suffix=".tmp", delete=False,
        ) as file:
            temporary_path = Path(file.name)
            json.dump(
                {"version": SETTINGS_VERSION, "values": settings},
                file,
                ensure_ascii=False,
                indent=2,
            )
            file.write("\n")
        os.replace(str(temporary_path), str(path))
    except (OSError, UnicodeError) as exc:
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except OSError:
                pass
        raise SettingsError("保存设置失败：{}".format(exc)) from exc
