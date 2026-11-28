# 内置 CC / RVP 色彩数据

本目录只提供本项目已经选定的两套 A7R III 色彩数据：槽 1 的 **CC** 和槽 2 的 **RVP**。它们是依据社区 A7C II `.a7look` 目标、结合 A7R III 实测响应重新拟合的近似效果，**不是富士原厂滤镜，也不保证与富士或真实胶片完全一致**。

当前只提供这两套内置配方，**未提供通用 LUT 导入或任意 `.a7look` 直接安装功能**。新的配方仍需建模、拟合、量化和实机验证。

## 文件内容

| 文件 | 用途 |
|---|---|
| `CC.json` | CC 的 3×3 矩阵和 405 节点三维表 |
| `RVP.json` | RVP 的 3×3 矩阵和 405 节点三维表 |
| `provenance.json` | 固定来源、许可说明、适用范围和拟合方法 |
| `verification.json` | 导出时的逐字节一致性和文件哈希记录 |

每套只含 18 字节矩阵与 1215 字节三维表的等价 JSON 表示。格式为 `sony-a7r3-fitted-look/1`：`matrix_s16` 是行优先排列的 9 个有符号 16 位整数，序列化采用小端；`grid_s7` 是原生字节顺序的 1215 个有符号整数，实际数值范围为 −64 至 63。不要把它当成常见 RGB `.cube` 表直接解释或上传。

两套配方共同使用的原厂色度参数由 `chroma_source` 指明在本机配置中的位置和预期哈希，安装器读取并核对后使用；`gamma_choice` 记录已验证的影调选择编号。这里不附原厂色度参数容器、完整影调曲线、固件或个人相机备份。这两个 JSON 是色彩数据，不是独立的相机安装程序。

## 来源和限制

来源固定为 `A7C2-Looks-and-DCP-3.0.3`：CC 使用 `Default-Six/2-Classic-Chrome.a7look`，RVP 使用 `Profiles/Fujifilm/Sony_ILCE-7CM2_Velvia.a7look`。`provenance.json` 记录来源包、具体成员和拟合结果的 SHA-256。该包原文许可、说明及署名保存在 `../THIRD_PARTY_LICENSES/look-package-3.0.3/`。

感谢 [QAQLeonard 的 A7C II tools / research](https://github.com/QAQLeonard/a7c2-tools) 提供色彩格式、模型与社区配方研究，也感谢 [Erlla 的 A7M4 custom firmware](https://github.com/Erlla/sony-a7m4-custom-firmware) 在自定义 LUT、路由和固件研究方面的工作。项目版本的许可并不相同：固定 3.0.3 配方包声明 MIT；拟合时使用的较新上游模拟器是 PolyForm Noncommercial，本目录没有附带其代码或校准数据。

导出检查确认这些矩阵、三维表与本项目保存的独立双槽数据完全一致，并能从 JSON 无损还原为原始字节。这是离线一致性验证，不代表导出时重新读取了相机，也不替代不同光照、曝光、白平衡、肤色和高饱和场景的实拍验收。

适用范围以应用程序支持的机型与固件检查为准；本批数据针对 ILCE-7RM3 固件 3.10、照片 P/A/S/M、sRGB、PP 关闭、创意风格三项调整为 0。白平衡由摄影者设置，不由这些数据强制覆盖。
