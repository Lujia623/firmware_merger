import os
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, scrolledtext, ttk

from tkinterdnd2 import DND_FILES, TkinterDnD

from merge_core import (
    MergeError,
    load_firmware,
    merge_firmware,
    parse_hex_number,
    parse_size_limit,
    save_output,
    validate_output,
)
from settings import SettingsError, default_settings_path, load_settings, save_settings


class MergerApp:
    def __init__(self, root, settings_file=None):
        self.root = root
        self.settings_file = Path(settings_file) if settings_file else default_settings_path()
        self._save_after = None
        self._loading_settings = False
        root.title("Boot + APP 固件合并工具")
        root.geometry("920x680")
        root.minsize(750, 590)
        self.boot_path = tk.StringVar()
        self.app_path = tk.StringVar()
        self.boot_addr = tk.StringVar()
        self.app_addr = tk.StringVar()
        self.output_path = tk.StringVar()
        self.fill = tk.StringVar(value="FF")
        self.limit = tk.StringVar()
        self.limit_unit = tk.StringVar(value="KB")
        self.overwrite = tk.BooleanVar()

        frame = ttk.Frame(root, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        self.input_row(frame, 0, "Boot 文件", self.boot_path, self.boot_addr)
        self.input_row(frame, 2, "APP 文件", self.app_path, self.app_addr)

        ttk.Label(frame, text="输出文件").grid(row=4, column=0, sticky="w", pady=6)
        output = ttk.Entry(frame, textvariable=self.output_path)
        output.grid(row=4, column=1, sticky="ew", padx=8)
        self.drop_target(output, self.output_path)
        ttk.Button(frame, text="选择保存路径", command=self.choose_output).grid(row=4, column=2)

        options = ttk.Frame(frame)
        options.grid(row=5, column=0, columnspan=3, sticky="w", pady=8)
        ttk.Label(options, text="BIN 填充（十六进制）").pack(side="left")
        ttk.Entry(options, textvariable=self.fill, width=8).pack(side="left", padx=(5, 15))
        ttk.Label(options, text="BIN 大小上限").pack(side="left")
        ttk.Entry(options, textvariable=self.limit, width=10).pack(side="left", padx=(5, 2))
        ttk.Combobox(
            options, textvariable=self.limit_unit, values=("B", "KB", "MB"),
            state="readonly", width=5,
        ).pack(side="left", padx=(0, 15))
        ttk.Checkbutton(options, text="允许覆盖已有输出文件", variable=self.overwrite).pack(side="left", padx=10)

        self.status = ttk.Label(frame, text="等待操作", font=("Segoe UI", 14, "bold"), foreground="#555555")
        self.status.grid(row=6, column=0, columnspan=3, sticky="w", pady=(2, 8))
        buttons = ttk.Frame(frame)
        buttons.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(2, 8))
        ttk.Button(buttons, text="开始合并", command=self.merge).pack(side="left")
        ttk.Button(buttons, text="导出日志", command=self.export_log).pack(side="left", padx=8)
        ttk.Button(buttons, text="清空日志", command=self.clear_log).pack(side="left")
        ttk.Label(frame, text="操作日志 / 合并结果").grid(row=8, column=0, columnspan=3, sticky="w")
        self.log_box = scrolledtext.ScrolledText(frame, wrap="word", state="disabled", height=15)
        self.log_box.grid(row=9, column=0, columnspan=3, sticky="nsew", pady=(5, 0))
        self.log_box.tag_configure("success", foreground="#087A32", font=("Segoe UI", 10, "bold"))
        self.log_box.tag_configure("error", foreground="#C62828", font=("Segoe UI", 10, "bold"))
        frame.rowconfigure(9, weight=1)
        self.log("就绪。BIN 需填写地址；HEX 地址留空使用原地址，填写则整体重定位。")
        self.log("BIN 大小上限填写正整数并选择 B、KB 或 MB（1 KB = 1024 B）；保存后按日志中的起始地址烧录。")
        self._load_saved_settings()
        for variable in self._setting_variables().values():
            variable.trace_add("write", self._schedule_save)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def _setting_variables(self):
        return {
            "boot_path": self.boot_path,
            "app_path": self.app_path,
            "output_path": self.output_path,
            "boot_addr": self.boot_addr,
            "app_addr": self.app_addr,
            "fill": self.fill,
            "limit": self.limit,
            "limit_unit": self.limit_unit,
        }

    def _load_saved_settings(self):
        try:
            values = load_settings(self.settings_file)
        except SettingsError as exc:
            self.log("{}（使用默认设置）".format(exc), "error")
            return
        if values:
            self._loading_settings = True
            try:
                for key, variable in self._setting_variables().items():
                    variable.set(values[key])
            finally:
                self._loading_settings = False
            self.log("已恢复上次路径和参数。")

    def _schedule_save(self, *_):
        if self._loading_settings:
            return
        if self._save_after is not None:
            self.root.after_cancel(self._save_after)
        self._save_after = self.root.after(500, self._save_settings)

    def _save_settings(self):
        self._save_after = None
        try:
            values = {key: variable.get() for key, variable in self._setting_variables().items()}
            save_settings(self.settings_file, values)
        except SettingsError as exc:
            self.log("{}；本次设置尚未保存。".format(exc), "error")

    def close(self):
        if self._save_after is not None:
            self.root.after_cancel(self._save_after)
            self._save_after = None
        try:
            values = {key: variable.get() for key, variable in self._setting_variables().items()}
            save_settings(self.settings_file, values)
        except SettingsError as exc:
            self.set_status("{}；请解决保存问题后重试关闭。".format(exc), "error")
            return
        self.root.destroy()

    def input_row(self, frame, row, label, path_var, address_var):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=(6, 0))
        entry = ttk.Entry(frame, textvariable=path_var)
        entry.grid(row=row, column=1, sticky="ew", padx=8, pady=(6, 0))
        self.drop_target(entry, path_var)
        ttk.Button(frame, text="选择文件", command=lambda: self.choose_input(path_var)).grid(row=row, column=2)
        details = ttk.Frame(frame)
        details.grid(row=row + 1, column=1, sticky="w", padx=8, pady=(3, 5))
        ttk.Label(details, text="BIN 加载地址 / HEX 重定位地址（十六进制）：").pack(side="left")
        ttk.Entry(details, textvariable=address_var, width=18).pack(side="left")

    def drop_target(self, widget, variable):
        widget.drop_target_register(DND_FILES)
        widget.dnd_bind("<<Drop>>", lambda event: self.drop_file(event, variable))

    def drop_file(self, event, variable):
        paths = self.root.tk.splitlist(event.data)
        if len(paths) != 1:
            self.log("错误：每次请拖入一个文件。")
            return
        variable.set(paths[0])
        self.overwrite.set(False)

    def choose_input(self, variable):
        path = filedialog.askopenfilename(filetypes=[("固件文件", "*.hex *.bin"), ("所有文件", "*.*")])
        if path:
            variable.set(path)
            self.overwrite.set(False)

    def choose_output(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".bin",
            filetypes=[("BIN 文件", "*.bin"), ("HEX 文件", "*.hex")],
            confirmoverwrite=False,
        )
        if path:
            self.output_path.set(path)
            self.overwrite.set(False)

    def log(self, message, level=None):
        self.log_box.configure(state="normal")
        text = "[{}] {}\n".format(datetime.now().strftime("%H:%M:%S"), message)
        self.log_box.insert("end", text, level or ())
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def set_status(self, message, level):
        colors = {"success": "#087A32", "error": "#C62828"}
        self.status.configure(text=message, foreground=colors[level])
        self.log(message, level)

    def clear_log(self):
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    def export_log(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".txt", filetypes=[("文本文件", "*.txt")], confirmoverwrite=False
        )
        if not path:
            return
        try:
            with open(path, "x", encoding="utf-8") as file:
                file.write(self.log_box.get("1.0", "end-1c"))
        except OSError as exc:
            self.log("日志导出失败（不会覆盖已有文件）：{}".format(exc))
        else:
            self.log("日志已导出：{}".format(path))

    def merge(self):
        overwrite = self.overwrite.get()
        self.overwrite.set(False)
        try:
            if not all((self.boot_path.get().strip(), self.app_path.get().strip(), self.output_path.get().strip())):
                raise MergeError("请选择 Boot、APP 和输出文件。")
            boot = load_firmware(self.boot_path.get().strip(), self.boot_addr.get())
            app = load_firmware(self.app_path.get().strip(), self.app_addr.get())
            image = merge_firmware(boot, app)
            output = Path(self.output_path.get().strip())
            fill, limit = 0xFF, 1
            if output.suffix.lower() == ".bin":
                fill = parse_hex_number(self.fill.get(), "BIN 填充值")
                limit = parse_size_limit(self.limit.get(), self.limit_unit.get())
                self.log("BIN 大小上限：{} {}（{:,} B）".format(
                    self.limit.get().strip(), self.limit_unit.get(), limit))
            validate_output(output, (boot, app), image, fill, limit)
            if output.exists() and not overwrite:
                raise MergeError("输出文件已存在；确认覆盖请勾选“允许覆盖已有输出文件”。")
            save_output(output, image, fill, overwrite)
            self.set_status("✅ 合并成功", "success")
            for name, firmware in (("Boot", boot), ("APP", app)):
                self.log("{}：{}；有效数据 {} 字节".format(name, firmware.path, len(firmware.image)))
                if firmware.path.suffix.lower() == ".hex" and firmware.original_start != firmware.image.minaddr():
                    self.log("  原始最低地址：0x{:08X}".format(firmware.original_start))
                for start, end in firmware.image.segments():
                    self.log("  地址段：0x{:08X} - 0x{:08X}（{} 字节）".format(start, end - 1, end - start))
            self.log("输出：{}；文件大小 {} 字节".format(output.resolve(), os.path.getsize(output)))
            self.log("合并地址范围：0x{:08X} - 0x{:08X}；有效数据 {} 字节".format(
                image.minaddr(), image.maxaddr(), len(image)))
            if output.suffix.lower() == ".bin":
                self.log("BIN 加载起始地址：0x{:08X}；空洞填充：0x{:02X}".format(image.minaddr(), fill))
        except (MergeError, OSError) as exc:
            self.set_status("❌ 合并失败：{}".format(exc), "error")
        finally:
            self.overwrite.set(False)


if __name__ == "__main__":
    root = TkinterDnD.Tk()
    MergerApp(root)
    root.mainloop()
