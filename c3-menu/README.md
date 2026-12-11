# A7R III：C3 菜单与五款颜色配方

这是目前在参考机上使用的五款版本：**CC、RVP、NC、GR Positive Film、GR Vivid**，另有 **Standard** 恢复入口。包含原生 C3 面板、上下选择与确认、矩阵／色表／Gamma、普通关机恢复，以及依赖原有 CC/RVP 重建的冷启动加载源码。

本目录是 **源码预览版**。旧版 Windows 安装器已撤下；它只有早期 CC/RVP 功能，不能安装本目录的新菜单。此处不提供适用于任意机身的一键安装程序，也不把源码 ZIP 当作可直接放进 SD 卡的安装包。

希望让 AI 协助时，从 [给 AI 的分步部署说明](../DEPLOY_FOR_AGENT.md) 开始。它明确区分现在能执行的准备／身份读取，以及尚待公开的本机采集、写入和回退步骤。

## 在已经部署的参考机上怎么用

1. 拍摄模式下将 C3 设为“未设定”，避免同时触发原厂功能。
2. 冷启动后等待原有 CC/RVP 重建结束，再按 C3 打开面板。
3. 上下选择、中央键确认；菜单显示 `SELECTED` 后使用。C3 可开关面板，MENU／半按快门可退出。
4. 选择 Standard 关闭自定义处理。**拍摄、连拍处理和写卡结束后再换配方。**

目标范围为 **ILCE-7RM3、固件 3.10、CX62001_CN2**；照片 P/A/S/M、sRGB、PP 关闭。自定义效果通过 Standard 承载，对比度／饱和度／锐度为 0。视频、其他固件和其他区域未纳入本版验证。

## 这五款是什么

| 菜单 | 来源目标 | 本版内容 |
| --- | --- | --- |
| CC | Classic Chrome | 拟合颜色＋适配 Gamma |
| RVP | Velvia | 拟合颜色＋适配 Gamma |
| NC | Classic Neg. | 拟合颜色＋适配 Gamma |
| GR Positive Film | GR 正片 | 拟合颜色＋适配 Gamma |
| GR Vivid | GR 鲜艳 | 拟合颜色＋适配 Gamma |

目标来自固定的 A7C II 社区配方包，经过 R3 适配；不是直接搬用 C2 的原始曲线，也不是原厂胶片模拟或跨机型精确复现。两款 GR 使用相同的适配 Gamma，颜色记录不同。每条记录同时包含矩阵、打包色表和 96 点 Gamma。

## 离线编译

需要 Python 3.10+ 和 GNU ARM Embedded 工具链。参考构建使用 **GCC 4.8.3 2014q1**；其他版本即使能编译，也不能直接继承此处的二进制验证结果。

在仓库根目录运行：

```powershell
python -m pip install -r c3-menu/requirements.txt
python c3-menu/build.py --toolchain-bin "C:/tools/gcc-arm-none-eabi-4.8.3-2014q1/bin"
python -m unittest discover -s c3-menu/tests -v
```

普通构建不需要固件文件，输出到被 Git 忽略的 `c3-menu/build/`：

- `ui.so`：含普通关机后按键重新绑定修复的 C3 菜单。
- `backend.ko`：矩阵、色表、取景及照片 Gamma 的内存钩子。
- `control.elf`：配方传输与状态控制器。
- `recipes.bin`：Standard 空记录＋五款配方，共 12,336 字节。
- `build-report.json`：产物哈希，以及可加载节与已验证版本是否一致。

编译和检查都不会连接相机。旧编译器可能生成随机临时文件名，导致 ELF 文件总哈希变化；因此同时比较实际加载的代码、数据、重定位节与地址布局。`matches_accepted_runtime` 应全部为 `true`，才能说明重建与此参考版本在这些方面一致。

### 开机加载部分

`src/boot/` 包含引导程序、UI 线程加载片段、启动脚本和锁逻辑。启动顺序为：原有 CC/RVP 重建 → 校验 → 隐藏状态的 UI → 初始 OFF 的配方后端。保留一轮启动只尝试一次的行为。

完整引导构建还依赖原实验中逐块核对的固件／颜色配置数据。公开仓库只保留其地址、长度和 SHA-256，**不发布整块机身数据或配置快照**。具备匹配本机研究数据的开发者可在仓库外提供 `pin-00.bin` 到 `pin-27.bin`：

```powershell
python c3-menu/build.py --toolchain-bin "C:/tools/gcc-arm-none-eabi-4.8.3-2014q1/bin" --pins-dir "C:/private/r3-pins"
```

构建器逐块核验后生成 `load.elf`、`launch.elf` 及对应哈希已更新的启动脚本。数据不匹配就停止；不要通过删校验来套用到另一台相机。引导程序仍固定参考环境的进程、线程和原生入口条件，不是通用安装器。

实际部署还需要同机备份、原有冷启动运行环境、当前状态核对及受控的写入流程；这些步骤尚未整理为本版公开部署工具。**不要直接运行控制器或把生成文件覆盖到未知状态的相机。** 普通源码编译成功不能代替另一台机身的部署验证。

## 已验证到哪里

- 五款滤镜的颜色变化、单张拍摄、回放、面板退出和 Standard 恢复，用户已在参考机上确认。
- 主机记录确认有取景和照片 Gamma 调用；这些计数是函数调用次数，不等于照片张数，也不是逐款精确色彩测量。
- 拔电池后的自动加载和一次普通关机再开机的 C3 恢复已确认。恢复修复按回调与按键特征重新识别输入组，避免依赖重启前的固定编号。
- 五款照片验收当轮为 M 档；P/A/S/M 路由有离线检查和此前菜单版本的实机基础，未把它们写成新版所有组合均已验收。

历史离线检查包含 19 项配方／UI、9 项控制器、7 项重启恢复、23 项引导及 15 项启动流程场景，摘要见 [validation-summary.json](reference/validation-summary.json)。这份摘要是历史结果，公开测试另行验证源码未变、配方数据和重新构建的产物；不声称公开测试重跑了完整原厂成像链路。

## 目录与来源

`src/ui/` 为本项目菜单；`src/backend/` 基于 [Kevin2651486613/a7r3-ram-extension-menu](https://github.com/Kevin2651486613/a7r3-ram-extension-menu/tree/8f75bc120140f178d30312e22bb16bdc159db542) 的 GPL-3.0 代码适配。保留矩阵、色表和 Gamma 通路，不加入 SD 扫描功能。配方来源和授权见根目录 [鸣谢](../ACKNOWLEDGEMENTS.md) 与 [第三方说明](../THIRD_PARTY_NOTICES.md)。

本次发布不包含个人手调配方、桌面调色工具、个人照片、相机备份或完整固件。运行钩子在 RAM 中；已部署参考机的开机组件存于设置分区，因此不能称为“完全不写闪存”。
