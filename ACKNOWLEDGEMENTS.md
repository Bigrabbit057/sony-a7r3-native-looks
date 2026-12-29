# 来源与鸣谢

感谢以下项目公开研究过程，使跨机型探索有了可比较的起点。

- **[Kevin2651486613 / a7r3-ram-extension-menu](https://github.com/Kevin2651486613/a7r3-ram-extension-menu/tree/8f75bc120140f178d30312e22bb16bdc159db542)**：C3 菜单的矩阵、色表和 Gamma 内存钩子适配基础，固定提交 `8f75bc120140f178d30312e22bb16bdc159db542`，GPL-3.0。衍生代码在 `c3-menu/src/backend/`，许可副本保留在 `THIRD_PARTY_LICENSES/a7r3-ram-extension-menu/`。本项目保留自己的 C3 菜单与电脑配方传输，不加入 SD 扫描功能。

- **[QAQLeonard / a7c2-tools](https://github.com/QAQLeonard/a7c2-tools)**，以及早期 [a7c2-fl23-research](https://github.com/QAQLeonard/a7c2-fl23-research)：A7C II 原生颜色表、`.a7look` 和成像近似模型研究。本项目的 CC/RVP 使用固定版本社区配方作为目标，再针对 R3 的实测响应拟合，未直接把 C2 固件搬到 R3。
- **[Erlla / sony-a7m4-custom-firmware](https://github.com/Erlla/sony-a7m4-custom-firmware)**：A7 IV 自定义颜色处理、配方承载与固件结构研究。此处致谢研究参考，不表示本仓库包含其固件或得到作者兼容性背书。
- **[ma1co / Sony-PMCA-RE](https://github.com/ma1co/Sony-PMCA-RE)**：Sony 相机 USB 通信与研究工具。
- **[voxivoid / recipe-lab-sony-pmca](https://github.com/voxivoid/recipe-lab-sony-pmca)** 和 [Sony A7R III Creative Studio](https://github.com/Bigrabbit057/sony-a7r3-creative-studio)：早期配方与 Windows 工具工作，为本项目的操作流程、备份和安装工具提供基础。新的原生色彩方案不等同于旧版白平衡联动。

## 胶片模拟与个人槽位

- **[Andrea Volpato / spektrafilm 0.3.4](https://github.com/andreavolpato/spektrafilm/tree/3bb2c2d2801ff68b92019cf1dbcbb133d60832bc)** 提供了 Kodak Gold 200 负片与 Portra Endura 相纸的模拟目标。Bigrabbit057 项目贡献者将其近似拟合为 A7R III 的颜色矩阵、405 个色表节点与 96 点 Gamma。第七格数据按 CC BY-SA 4.0 分享，详见[原始许可](THIRD_PARTY_LICENSES/spektrafilm/SPEKTRAFILM_LICENSE.txt)和[改动记录](THIRD_PARTY_LICENSES/spektrafilm/CHANGELOG.txt)。
- USER COLOR 的公开示例组合了 CC 的矩阵和色表与 GR Positive Film 的 Gamma。机主私人配方未包含在公开示例中。

## 固定目标来源

目标包：`A7C2-Looks-and-DCP-3.0.3.zip`。

SHA-256：`262adab37aef426e13bd25b3bbbb1d90e180acacb2e3ee3fa79011f2f91559a4`。

| 本项目配方 | 包内目标 |
| --- | --- |
| CC | `Default-Six/2-Classic-Chrome.a7look` |
| RVP | `Profiles/Fujifilm/Sony_ILCE-7CM2_Velvia.a7look` |
| NC | `Default-Six/1-Classic-Neg.a7look` |
| GR Positive Film | `Default-Six/5-GR-Positive-Film.a7look` |
| GR Vivid | `Profiles/Ricoh GR III/Sony_ILCE-7CM2 RICOH GR III Camera Vivid (GR Look, a7C2 WB).a7look` |

该包附有 MIT 授权说明；原始授权与作者信息保留在 `THIRD_PARTY_LICENSES/look-package-3.0.3/`。这不意味着所有后续版本的 A7C II 工具都采用同一许可。

实际计算目标时使用的 C2 模型版本为 `68a08af8e55da76714a9127fed7f18bcdf0979d4`，其工具许可为 PolyForm Noncommercial 1.0.0。本仓库不复制分发该模拟器或其校准数组；需要复现实验者应自行查看上游对应版本及许可。较早研究版本 `782785641ca9f8b984940c7274b48706219e0da4` 的 MIT 授权不能套用到所有新文件上。

R3 的矩阵响应采样、三维表辨识、独立槽位适配及冷启动恢复来自本项目的研究与实机验证。拟合目标是社区近似模型，不是经富士认证的标准。
