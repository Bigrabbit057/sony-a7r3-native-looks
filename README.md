# Sony A7R III Native Looks

在 Sony A7R III 上按 **C3** 打开菜单，选用直出风格，或切回 **Standard**。本版加入 **GOLD 200 V3**，并把第六格留给使用者自己的配方。取景和照片处理都使用颜色矩阵、三维色表和 Gamma 曲线。

**当前为七槽源码预览。** 六款固定风格来自两条拟合路线，另有一个可替换的示例槽。已有单台参考机实拍记录。公开仓库可以离线构建、核对配方并在 Windows 上读取机身身份，暂未提供适用于另一台机身的完整安装和回退工具。

| 你想做什么 | 从这里开始 |
| --- | --- |
| 让 Agent 在你的电脑上逐步检查 | [部署说明与可复制的任务提示](DEPLOY_FOR_AGENT.md) |
| 了解社区风格、手动调色和胶片模拟如何给 R3 使用 | [滤镜拟合过程与实测边界](docs/C3_FITTING.md) |
| 编译代码、导入个人配方、核对已有文件 | [C3 菜单源码与构建说明](c3-menu/README.md) |

## 菜单里有什么

| 位置 | 名称 | 目标或用途 |
| --- | --- | --- |
| 0 | Standard | 关闭自定义处理，保留菜单 |
| 1 | CC | Classic Chrome |
| 2 | RVP | Velvia |
| 3 | NC | Classic Neg. |
| 4 | GR Positive Film | GR 正片 |
| 5 | GR Vivid | GR 鲜艳 |
| 6 | USER COLOR | 可导入自己的调色结果。公开示例使用 CC 的颜色和 GR Positive Film 的曲线 |
| 7 | GOLD 200 | 用 Spektrafilm 模拟 Kodak Gold 200 与 Portra Endura 相纸，再拟合到 R3 |

前五款参考固定版本的 A7C II 社区配方。Gold 200 拟合颜色与影调，不含颗粒或光晕。各款均为近似效果，未获相机或胶片厂商认证。

## 先在电脑上试试

在仓库根目录使用 Python 3.10 或更新版本运行下列命令。无需接相机、下载固件或安装 ARM 编译器。

```powershell
python c3-menu/build.py --recipes-only
python c3-menu/verify_bank.py c3-menu/build/recipes-only/recipes.bin
```

输出应为 `16448` 字节、`matches: true`、`camera_accessed: false`。配方文件只包含颜色数据，不能单独装机。需要完整源码构建时，按 [C3 指南](c3-menu/README.md) 准备工具链。

## 已经部署的参考机

测试机为 **ILCE-7RM3，固件 3.10，区域 CX62001_CN2**。照片模式 P/A/S/M，sRGB，PP 关，原厂 Standard 的对比度、饱和度、锐度均为 0。其他机型、区域、固件和视频未验证。

- 拍摄模式下把原厂 C3 功能设为“未设定”。按 C3 打开面板，上下移动，中键确认。看到 `SELECTED` 后再拍摄。C3、MENU 或半按快门可退出。
- **等拍摄、连拍处理和写卡都结束再换滤镜。** 按 C3 选回 Standard 可以关闭自定义效果。
- 前五款及 Gold 200 已在参考机确认颜色变化、拍摄、回放与切回。参考机第六格使用机主自己的配方，公开示例只做了离线验证。七槽版本有一次冷启动未载入菜单，第二次成功。普通关机再开机的独立实机验证来自此前五款版。详见 [验证记录](c3-menu/README.md#验证记录)。

## 发布范围与许可

[旧版双槽 Windows 安装器](docs/EARLY_PREVIEW.md)已撤下，根目录的旧应用不支持这套 C3 菜单。GitHub 源码 ZIP 无法直接用于 SD 卡安装。菜单程序运行在 RAM，自动加载依赖设置分区里的文件和原有的 CC/RVP 重建环境。请勿用旧安装器覆盖已有菜单。

- 项目代码采用 GPL-3.0-only。成像后端源自 [Kevin2651486613 的 A7R III 项目](https://github.com/Kevin2651486613/a7r3-ram-extension-menu)，社区风格目标保留原 MIT 许可。
- Gold 200 配方数据由 Bigrabbit057 项目组根据 [Andrea Volpato 的 spektrafilm](https://github.com/andreavolpato/spektrafilm) 模拟输出拟合，以 [CC BY-SA 4.0](THIRD_PARTY_LICENSES/spektrafilm/SPEKTRAFILM_LICENSE.txt) 分享。分发配方时请保留署名、许可和[改动说明](THIRD_PARTY_LICENSES/spektrafilm/CHANGELOG.txt)。
- [鸣谢与版本来源](ACKNOWLEDGEMENTS.md) · [第三方说明](THIRD_PARTY_NOTICES.md) · [早期双槽项目](docs/LEGACY_CC_RVP.md)

公开仓库不附私人调色参数、照片、序列号、机身备份或完整固件。本项目与 Sony、Fujifilm、Ricoh、Kodak 无隶属关系。
