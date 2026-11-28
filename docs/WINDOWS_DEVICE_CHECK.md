# Windows 设备检查验收包

**这是开发验收包，不是已经交付的安装器，也不是公开发行版。**

双击 `NativeLooksDeviceCheck.exe` 后会打开本机浏览器页面。程序不会自动连接相机；只有点击读取后才检查连接的设备。此包使用真实 USB 读取完整配置，安装、修复、卸载写入按钮仍禁用。

读取完整配置需要进入诊断服务，并在临时目录放置、运行和清理固定的读取辅助程序；它不是只读取 USB 型号信息，但不安装配方、启动钩子或修改颜色配置。发生错误时保留本机日志，不把未知状态当成成功。

目前仅针对 ILCE-7RM3、固件 3.10、CN2 的已知配置进行开发验收，不代表其他相机或固件兼容。读取前使用照片 M 挡、sRGB、原厂标准三项为 0、PP 关闭及 USB 海量存储。暂不需要摄影灯或色卡。

程序不会安装、卸载或替换 USB 驱动。真实设备读取依赖现有 libusb-win32 / libusb0 驱动；缺失时应明确停止。包内不携带系统 USB DLL。

## 构建

开发者另有明确启用写入的独立验收入口，见 [安装与恢复开发验收](WINDOWS_INSTALLER_ACCEPTANCE.md)。它不会改变本 DeviceCheck 入口的只读限制。

在 Windows x64 Python 环境中准备 `requirements-device-build.txt` 的固定依赖版本，然后运行：

```powershell
python build_windows_installer.py --output C:\builds\native-looks-device-check-001
```

输出目录必须不存在。脚本不会删除旧构建、自动下载依赖或连接相机。它先按固定白名单复制不可变源码快照，再从该快照构建，使用本项目 USB hook 禁止构建时探测 USB。原来的 `build_windows.py` / `NativeLooksPreview.exe` 仍是独立的纯界面演示包。

成品包含对应的 `source/`、完整依赖许可证、`BUILD_PROVENANCE.json`、逐文件 `SHA256SUMS.json`；外层 `build-result.json` 记录 ZIP 校验值。源码中没有用户备份、Sony 原厂固件、照片、日志或已组装的实机私有数据。`runtime/launcher/launch.elf` 和合成占位模板属于项目自身辅助程序，保留其源码。

构建后会实际运行 EXE 的 `--startup-check 报告路径.json` 同义检查入口，验证冻结程序运行时、资源、本机 HTTP 页面和状态、写入按钮拒绝；此检查屏蔽 USB 设备入口，不打开相机。只有成功且标记为冻结程序的报告才会完成打包；检查报告采用原子写入。也可单独执行该入口复测。

USB hook 必须打包 libusb0、libusb1、openusb 三个纯 Python 包装器，因为 PyInstaller 的运行时钩子会导入三者。这不等于枚举设备、切换实际 USB 后端或附带系统 DLL；设备连接仍明确使用现有 libusb0。

构建成功只表示打包和离线启动检查完成，不表示已完成实机验收。发布前仍需独立验证设备读取、错误清理、安装与恢复路径，不能把此包称作可用安装器。
