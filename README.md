# Boot + APP 固件合并工具

Windows 桌面工具，支持 Intel HEX 和 BIN 混合输入、HEX 或 BIN 输出。合并不会修改固件的机器码，也不会检查固件与芯片是否匹配。

## 使用方法

1. 启动 `dist\FirmwareMerger.exe`，选择或拖入 Boot 和 APP 文件。
2. BIN 输入必须填写十六进制加载地址；HEX 地址留空时使用文件内地址，填写时将最低数据地址平移至该地址。
3. 选择输出路径和 BIN 或 HEX 格式。
4. 输出为 BIN 时，填写正整数大小上限，并选择单位 `B`、`KB` 或 `MB`。这里 `1 KB = 1024 B`、`1 MB = 1024 KB`。文件大小上限包含地址空洞填充；超过上限时会拒绝导出。填充字节使用十六进制填写，默认 `FF`。
5. 点击“开始合并”。窗口顶部和日志会用绿色粗体标记“合并成功”，或用红色粗体标记“合并失败”并显示原因。成功时还会显示输入地址段、输出文件大小，以及 BIN 的烧录起始地址。

HEX 输出保留稀疏地址；重定位会同步调整其入口地址。BIN 文件不包含加载地址，烧录 BIN 时必须使用日志显示的地址。输入存在数据地址重叠或两个入口地址冲突时会拒绝合并。已有输出文件默认不覆盖；需要覆盖时勾选主界面的确认选项。始终禁止覆盖输入文件。

操作结果和错误在主窗口中显示，不弹出提示窗口；文件选择仍使用 Windows 文件选择对话框。日志可手动导出，导出不会覆盖已有文件。

程序会自动保存并在下次启动时恢复 Boot/APP/输出路径、加载及重定位地址、BIN 填充值、大小上限和单位。设置保存在当前 Windows 用户的 `%APPDATA%\FirmwareMerger\settings.json`；覆盖确认不会保存，每次启动和合并后都需重新确认。设置文件损坏时会在日志中提示，并使用默认设置启动。若设置无法保存，窗口会显示错误；关闭时保存失败会保持窗口打开，便于处理后重试。

## 编译 EXE（Windows）

在 Windows 上安装 Python 3.8 或更高版本。打开 PowerShell，在**仓库根目录**执行以下命令：

```powershell
Set-Location .\tools\firmware_merger
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name FirmwareMerger app.py
```

以上命令会先建立独立的 Python 环境，安装依赖，运行测试，然后编译 EXE。成功后可在 `tools\firmware_merger\dist\FirmwareMerger.exe` 找到程序。`--onefile` 将程序打包为单个 EXE，`--windowed` 不显示控制台窗口。首次安装依赖时需要网络连接 PyPI；如果网络不可用，可在可联网的 Windows 环境执行这些步骤。

不想编译 EXE 时，也可以用已创建的虚拟环境运行源码：

```powershell
Set-Location .\tools\firmware_merger
.\.venv\Scripts\python.exe app.py
```
