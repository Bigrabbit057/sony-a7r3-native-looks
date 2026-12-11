> **历史文档：2026-12-11 已撤下旧 Windows 安装器。以下记录仅对应早期 CC/RVP 双槽，不是当前五款 C3 菜单的安装说明。当前项目见 [C3 菜单源码](../c3-menu/README.md)。**

# Sony A7R III Native Looks

为 Sony A7R III 的创意风格自定义槽装入固定 CC、RVP 配方，并在冷启动后重建配方运行状态。

**0.1.0-preview.1 是可写入相机的抢先预览版，不是稳定版。** 一台参考机已完成 v6 安装及用户拔电池重建检查，CC/RVP 名称与颜色切换可用。**新版一键卸载及随后重装尚未完成实机验收。** 卸载配置源遗漏的修复方法已通过专用工具与冷启动核对，尚不能代替新版 Windows 卸载流程的完整验证。需要可靠卸载保证的用户请等待后续版本。

[旧发布记录（安装器已撤下）](https://github.com/Bigrabbit057/sony-a7r3-native-looks/releases/tag/v0.1.0-preview.1) · [Windows 使用说明及已知限制](EARLY_PREVIEW.md)

首次连接前必须设置：**USB 海量存储、照片 M 挡、上方原厂 Standard / 标准、对比度/饱和度/锐度均为 0、sRGB、PP 关闭**。设置不符不能部署。解压整个 ZIP 后运行 `NativeLooksInstallerAcceptance.exe`；需要现有可用的 libusb-win32/libusb0 驱动。本包不自动安装驱动。

**USB 驱动注意：两个设备身份都需要使用 libusb-win32。** 海量存储时通常为 `054C:0BEF`（A7R3），程序进入诊断模式后为 `054C:0336`（SonyUSB）。只给前一个安装驱动不代表后一个也已就绪；当前版本不使用 WinUSB。[查看双设备身份驱动说明](USB_DRIVER.md)。

安装涉及同机备份和逐项核对，参考机整轮约 25 分钟。请保留 `%LOCALAPPDATA%\SonyA7R3NativeLooks\installer-acceptance` 下的完整记录；不要公开上传其中的机身备份。首版不支持旧 Recipe Lab 或研究版覆盖迁移，也不附带整份相机固件或个人备份。

## 首版范围

- 自定义槽 1：**CC**，以社区 Classic Chrome `.a7look` 为拟合目标。
- 自定义槽 2：**RVP**，以社区 Velvia `.a7look` 为拟合目标。
- 两个槽采用独立风格路由；照片 sRGB 下可与原厂 Standard / Landscape / Vivid 切换。
- 冷启动后重建，完成时发出三次短提示音；需要开启相机的 **音频信号 / Audio signals**。播放音量不是这个开关。
- 重建后手动切一次 **原厂标准 → CC 或 RVP**，再开始拍照。

目前只计划支持 **ILCE-7RM3、固件 3.10、CX62001_CN2 区域**，照片模式、sRGB、PP 关闭。研究阶段在一台相机上完成验证；不是所有同型号、A7R IIIA 或其他固件的兼容承诺。Adobe RGB、视频和黑白风格不属于本次验收范围。

不提供任意 LUT / DCP / `.a7look` 一键导入，也不附带其他风格。CC/RVP 是社区目标在 R3 上的近似，不是富士官方胶片模拟，更不代表胶片的精确复现。

## 怎么改变直出

我们修改相机颜色处理使用的矩阵、三维表和风格选择关系，让机内 JPEG 使用拟合后的颜色与影调。菜单中的简称用来选择这两套固定配方。它与只调整对比度、饱和度、锐度或白平衡的 Recipe Lab 配方不同。

配方运行部分在内存中应用；自动重建组件保存在相机设置分区，并复用蓝牙启动脚本的入口。**首次安装会涉及持久化启动文件修改，不能称为“完全不改闪存”或“零风险”。** 备份用于受控回退，不等于已有独立救砖能力。

颜色配置源与运行时颜色表必须分别核对；只恢复菜单名称或确认 RAM 原值，不能证明卸载完成。2026-11-29 的参考机检查已观察到这两份数据不同，卸载验收须包含配置源恢复和随后断电重启的检查。

## 开发状态与文档

- [当前验证范围](VALIDATION.md)
- [拟合方法与新增配方流程](FITTING.md)
- [来源与鸣谢](../ACKNOWLEDGEMENTS.md)
- [Windows 安装器实现状态](INSTALLER.md)
- [Windows 只读检查](WINDOWS_DEVICE_CHECK.md)
- [开发者受控安装验收入口](WINDOWS_INSTALLER_ACCEPTANCE.md)

离线界面演示：

```text
python app.py --demo
```

演示不会导入 USB 驱动或访问相机。默认源码入口与 `--inspect` 保持只读；预览安装器使用独立的 `--installer-acceptance` 写入入口，功能范围和未完成验证见下载说明。

源码模式不带模式参数时可以显式点击读取机身身份；单纯身份读取不代表配方状态核对通过。`NativeLooksPreview.exe` 固定为纯演示。

开发用 `NativeLooksDeviceCheck.exe` 仍为独立的只读工具。下载页的预览安装器在 v6 的安装与重建版本基础上更新页首说明，没有改变配方和启动流程。版本和具体证据边界见 [验证记录](VALIDATION.md)。

## 许可

应用代码采用 GPL-3.0-only。配方与第三方组件分别保留各自许可证；详见 [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)。相机固件、个人备份和第三方模型不因为被本项目引用就变成本项目的开源代码。

本项目与 Sony、Fujifilm 无隶属关系。
