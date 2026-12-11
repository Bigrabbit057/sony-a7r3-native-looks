# Sony A7R III Native Looks

给 A7R III 加一个 **C3 呼出的机内菜单**，在 **CC、RVP、NC、GR Positive Film、GR Vivid** 之间选择直出颜色，并可切回 **Standard**。五款配方均接入颜色矩阵、色表和 Gamma；参考机已完成单张拍摄、回放、拔电池重建及普通关机后的菜单恢复测试。

**当前发布：C3 五款滤镜源码预览版，2026-12-11。**

→ **[进入 C3 菜单项目：源码、配方、编译与验证说明](c3-menu/README.md)**

## 已完成的功能

- **C3 菜单**：按键开关，上下选择、中央键确认；MENU／半按快门退出。C3 需在原厂自定义按键中设为“未设定”。
- **五款颜色配方**：CC / Classic Chrome、RVP / Velvia、NC / Classic Neg.、GR Positive Film、GR Vivid，另有 Standard 恢复入口。
- **颜色与影调**：矩阵、色表、取景和照片 Gamma 一起接入；配方是社区目标在 R3 上的近似适配。
- **开机恢复**：沿用已有 CC/RVP 冷启动重建，再加载菜单和后端；普通关机再开机时重新识别按键组，修复 C3 失效问题。
- **照片 P/A/S/M 路由**：已接入；具体实机与离线验证边界见 [项目说明](c3-menu/README.md#已验证到哪里)。

## 当前怎么获得和使用

本仓库现在提供**项目源码和固定配方**，可离线编译与研究。参考机上的功能已可用，但尚未整理为适用于其他机身的新版一键部署工具。

**旧 `v0.1.0-preview.1` Windows 安装器已撤下。** 它只对应早期 CC/RVP 双槽，不支持当前 C3 五款版本，请勿拿旧安装器覆盖新的研究环境。历史源码、标签和验证记录保留作参考；GitHub 的 “Source code” ZIP 是源码快照，不是相机安装包。

源代码从 [c3-menu/](c3-menu/) 开始；根目录原有 Windows 程序属于历史双槽工具，本次没有将它升级为五款安装器。

## 使用范围

参考环境为 **Sony ILCE-7RM3、固件 3.10、CX62001_CN2**，照片、sRGB、PP 关闭。仅一台参考机的经验，不代表 A7R IIIA、其他固件或区域的兼容承诺。

**等拍摄、连拍处理和写卡全部结束后再换滤镜。** 当前没有承诺在处理中的照片与随后切换的配方之间进行完整隔离。取景和 JPEG 效果已做定性检查，尚未做多场景、逐款的精确色彩匹配。

运行钩子在 RAM 中，冷启动组件保存在设置分区；部署仍涉及持久化文件，不能称为完全不写闪存。公开源码不附个人照片、机身备份、完整固件或私人手调配方。开机加载依赖的本机校验数据只公开哈希，不提供可直接套用到未知机身的写入流程。

## 来源与许可

应用与菜单代码采用 **GPL-3.0-only**。成像后端适配自 [Kevin2651486613/a7r3-ram-extension-menu](https://github.com/Kevin2651486613/a7r3-ram-extension-menu)，保留 GPL 来源说明；配方目标的 MIT 许可单独保留。感谢 A7C II、Sony-PMCA-RE 和相关 Sony 社区项目的公开研究。

- [来源与鸣谢](ACKNOWLEDGEMENTS.md)
- [第三方许可说明](THIRD_PARTY_NOTICES.md)
- [C3 编译与验证说明](c3-menu/README.md)
- [早期 CC/RVP 双槽项目说明（历史）](docs/LEGACY_CC_RVP.md)
- [早期安装器说明（已撤下）](docs/EARLY_PREVIEW.md)

本项目与 Sony、Fujifilm、Ricoh 无隶属关系。
