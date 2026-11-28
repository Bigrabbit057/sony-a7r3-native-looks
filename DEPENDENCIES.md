# USB 读取依赖与第三方代码

当前 `hardware.Device().read()` 只读取型号、固件、地区及用于本机身份绑定的序列号。它会短暂进入 Senser 诊断服务，并在结束时退出；不会启用 shell、改设置、上传 ELF 或安装配方。读到型号不代表已核对颜色数据，返回的 `compatible` 始终为 false。

- Python 3.10+ 标准库。
- PyUSB 1.3.1：USB 传输，BSD 3-Clause；独立安装包依赖，不复制进 vendor。
- pycryptodomex 3.24.1：Sony-PMCA-RE 的 SHA256 依赖；独立安装包依赖，不复制进 vendor。冻结发布时应包含安装分发中的许可证。
- Windows libusb-win32 驱动及系统 `libusb0.dll`：用户单独安装，程序不分发系统 DLL，也不修改驱动。
- Sony-PMCA-RE：来源 <https://github.com/ma1co/Sony-PMCA-RE>，MIT，版权 ma1co。已复制完整许可到 `transport_vendor/LICENSE.txt`。

Vendor 来自本地旧项目的已用源码快照，原始 commit 未记载，因此不虚构上游 commit。每个原样复制文件的 SHA256 及裁剪记录见 `transport_vendor/SOURCE_FILES.json`。仅保留 USB、Senser 后端、身份属性/backup 解析所需模块；不包含 APK、应用商店、下载、CameraShell 或原 RecipeLab 业务。底层上游类仍保留其原有方法。身份读取使用新写的 `read_session.read_identity`；完整采集与安装通过独立的显式 `run_session` 回调进入固定工作流。

本地改动：`pmca/platform/__init__.py` 改为空包入口，避免导入上游交互 shell；`read_session.py` 从上游 MSC/Senser 会话逻辑改写为固定身份读取，加入失败/回调拒绝时退出诊断服务，禁止无回调进入 shell。`pmca/usb/driver/generic/libusb.py` 枚举时显式使用已检查的 libusb0，避免自动选择另一种驱动后端。文件枚举只允许 MSC 或已存在的 Senser，不支持固件更新模式或多相机。退出服务沿用上游 StopSenser 请求；USB 断开导致的退出错误有可能无法独立确认，不能把请求发出等同于已核对机内状态。

Windows 冻结构建必须使用 `--additional-hooks-dir hooks`，并设置 `PYINSTALLER_USB_HOOK_SKIP_PYUSB_DISCOVERY=1`。本地 `hook-usb.py` 不调用 USB 库，不枚举设备，不自动收集系统驱动。不要直接使用会探测主机 USB 的默认第三方 hook。程序 import 或创建 `Device()` 不会连接相机；只有用户选择读取时调用 `read()`。

USB 互斥沿用 `Local\\A7R3CreativeStudioUSB-v1`，避免旧 Creative Studio 与新工具同时打开相机。上述身份读取适配器的 fingerprint 仅保存在进程私有成员，不返回前端、不保存设置快照。完整采集和安装路径则会在本机私有记录中保存机身指纹、设置及原值；这些材料不进入公开源码或发行包。

这是只读连接准备模块，不是完整首装器。其他型号/固件/地区拒绝继续；即使身份匹配，也不提供安装按钮可用性的确认。

新增安装流程使用独立的 `camera_io.Session`、`capture.CaptureIO` 和 `install_workflow`，与上述身份读取接口不同：配置采集会暂存并运行固定的只读 helper，私有日志和完整设置保存在本机；显式安装流程还包含固定范围写入。它们不会在 import/构造时访问相机。开发验收入口已接通写入；默认和 `--inspect` 仍只读，公开安装器尚未通过全部实机验收。不得把这一路径描述成“只读型号”或“完全不上传程序”。
