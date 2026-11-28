# Sony A7R III Native Looks

为 Sony A7R III 的创意风格自定义槽装入固定 CC、RVP 配方，并在冷启动后重建配方运行状态。

**当前是发布准备中的源码，Windows 安装器尚未完成公开交付验收。** 界面演示、只读检查和可写的开发验收入口是不同用途；请不要把启动测试通过当成安装成功。本仓库不会附带整份相机固件或研究机备份。参考机上的研究版双槽、冷启动重建、完成提示已经实测；公开事务首次安装和卸载仍待验收，首版不提供旧版迁移。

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

## 开发状态与文档

- [当前验证范围](docs/VALIDATION.md)
- [拟合方法与新增配方流程](docs/FITTING.md)
- [来源与鸣谢](ACKNOWLEDGEMENTS.md)
- [Windows 安装器实现状态](docs/INSTALLER.md)
- [Windows 只读检查](docs/WINDOWS_DEVICE_CHECK.md)
- [开发者受控安装验收入口](docs/WINDOWS_INSTALLER_ACCEPTANCE.md)

离线界面演示：

```text
python app.py --demo
```

演示不会导入 USB 驱动或访问相机。默认源码入口与 `--inspect` 保持只读；独立的 `--installer-acceptance` 入口明确启用开发验收写入，不是对外可用性的承诺。

源码模式不带模式参数时可以显式点击读取机身身份；单纯身份读取不代表配方状态核对通过。`NativeLooksPreview.exe` 固定为纯演示。

开发用 `NativeLooksDeviceCheck.exe` 已通过参考机完整只读检查，但写入仍禁用；它不是对外发布的安装器。另行构建的 `NativeLooksInstallerAcceptance.exe` 已接通严格原厂首装与同机记录卸载，v2 包通过无设备启动检查，实机安装与卸载仍待完成。版本和范围见 [验证记录](docs/VALIDATION.md)。

## 许可

应用代码采用 GPL-3.0-only。配方与第三方组件分别保留各自许可证；详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。相机固件、个人备份和第三方模型不因为被本项目引用就变成本项目的开源代码。

本项目与 Sony、Fujifilm 无隶属关系。
