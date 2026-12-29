# C3 菜单与七槽配方

本目录包含 **Standard + CC / RVP / NC / GR Positive Film / GR Vivid / USER COLOR / GOLD 200**。菜单每屏显示四项，从 Standard 向上一次即可到 GOLD 200。第六项为可替换的示例。实际拍摄设置见[项目首页](../README.md)，拟合目标与误差见[滤镜拟合说明](../docs/C3_FITTING.md)。

**这是源码预览。** 构建命令均离线运行。首次接触这个项目的 Agent 请先读 [DEPLOY_FOR_AGENT.md](../DEPLOY_FOR_AGENT.md)，了解公开工具能验证哪些步骤。

## 配方打包与核对

以下命令均从仓库根目录运行。Python 3.10+ 的标准库即可完成。

```powershell
python c3-menu/build.py --recipes-only
python c3-menu/verify_bank.py c3-menu/build/recipes-only/recipes.bin
```

构建器为 Standard 写入一条空记录，再按菜单顺序写入 7 条固定长度记录。每条 2,056 字节，共 **16,448 字节**。公开默认版的 SHA-256 为 `e585f708a19c3a4c0655a4e3e5341fbb2fd735d0e5f737a92539278e4b94fcc1`。

`verify_bank.py` 可以比较任意本地副本，包括已经读回并保存的配方文件。退出码 0 表示完整一致，1 表示字节或长度不同，2 表示输入或命令有误。请同时看 `bytes` 和 `different_slots`，末尾多出的数据可能不属于任何槽位。它不读取 USB，也无法证明相机已经加载。

### 给第六格换配方

可用仓库里的 RVP 做一次离线练习。第二条命令要传入与第一条相同的输入。

```powershell
python c3-menu/build.py --recipes-only --user-recipe c3-menu/recipes/rvp.json
python c3-menu/verify_bank.py c3-menu/build/recipes-only/user/recipes.bin --user-recipe c3-menu/recipes/rvp.json
```

第 2 项仍是 RVP，第 6 项用同样的颜色和曲线，菜单名称仍为 USER COLOR。去掉核对命令的 `--user-recipe` 后，应用公开默认示例比较，预期只报告第 6 项不同。个人 JSON 建议放在仓库外。导入只处理以下两种已计算好的数据。

- `r3-recipe-lab-hsl-draft/2`，读取导出草稿已有的矩阵、色表和曲线。只改滑块描述无法改变已拟合的参数。
- `r3-c3-fixed-recipe/1`，可参考 [user.json](recipes/user.json)。导入时重写槽号为 6，原始槽号不影响其他记录。若提供 `packed_grid_hex`，它必须和重新打包的色表一致。手工编辑色表后可在**外部输入副本**中去掉该字段再重新打包。

| 字段 | 检查 |
| --- | --- |
| `native_matrix` | 3 × 3 整数，范围 −4096 至 4096 |
| `grid_absolute` | 405 × 3 整数，范围 −64 至 63。按 9 × 9 × 5 节点的奇偶分组排序，每节点打包为 4 字节 |
| `gamma_u10` | 96 个非递减整数，范围 0 至 1023。Gold 200 保留首末值 19 和 915 |

构建器核对公开配方后才替换第六格。它不能直接解释任意 `.cube`、`.a7look` 或 RAW。分发生成的配方时，请同时保留[来源与许可](../THIRD_PARTY_NOTICES.md)及相应的授权文件。

## ARM 编译

在 Python 环境中安装依赖。参考工具链为 GNU ARM Embedded GCC 4.8.3 2014q1，把示例路径换成本机实际目录。

```powershell
python -m pip install -r c3-menu/requirements.txt
python c3-menu/build.py --toolchain-bin "C:/tools/gcc-arm-none-eabi-4.8.3-2014q1/bin"
python c3-menu/verify_bank.py c3-menu/build/recipes.bin
python -m unittest discover -s c3-menu/tests -v
```

默认在 `c3-menu/build/` 生成菜单 `ui.so`、成像后端 `backend.ko`、控制器 `control.elf`、配方 `recipes.bin` 和 `build-report.json`。加 `--user-recipe` 时默认输出到 `build/user/`。测试中的产物比较只检查未自定义的默认构建目录，缺少报告时会跳过。

`matches_accepted_runtime` 对照的是[公开构建参考](reference/accepted-artifacts.json)。旧版工具链有时会把路径或临时文件名写进符号表，所以对 ELF 逐项比较加载节、重定位节和布局，对配方则比较整个文件。默认构建应全部匹配。自定义第六格后允许且仅允许 `recipes.bin` 与默认版不一致，须另用同一份个人输入核对。

### 引导构建的边界

原有冷启动流程先重建 CC/RVP，再验证环境并加载隐藏菜单，后端初始为关闭状态。每次冷启动只尝试加载一次。旧文件名中的 `five` 沿用已有路径，不能据此判断运行版本。

已有匹配本机研究资料的维护者可在离线编译时另传 `--pins-dir` 和独立的 `--out` 目录。需要 28 个本地文件 `pin-00.bin` 至 `pin-27.bin`，长度及哈希见 [boot-layout.json](reference/boot-layout.json)。仓库不附这些原始数据。额外输出包含启动组件、更新过文件校验值的脚本，以及含私有数据的中间文件。**不要公开这类输出，也不要把它们直接写入相机。**

## 验证记录

- **公开版离线验证**涵盖七个槽位、滚动、首尾循环、截断数据、用户配方替换及开机模拟。公开单元测试和维护者本地模拟分别记录在 [publication-check.json](reference/publication-check.json) 和 [validation-summary.json](reference/validation-summary.json)。
- **参考机实拍**确认前五款，以及后来加入的 Gold 200 可以选择、拍摄、回放和切回。第六格在参考机上为私人调色，公开示例没有实拍。记录中的取景和照片处理计数是函数调用次数，不能换算成拍摄张数。
- **冷启动**曾出现底层重建完成并响三声，但菜单在加载前停止（`ui-failed-38`）。第二次冷启动成功。提示音只表示底层重建状态。第二次按键前多等了约 15 秒，尚未确定原因或发生概率。
- **普通关机恢复**的实机记录来自五款版。七槽版完成了离线唤醒模拟，尚无同等的独立开关机验收。只在一台 ILCE-7RM3 3.10 CX62001_CN2 上观察过实机表现。

许可与代码来源见[鸣谢](../ACKNOWLEDGEMENTS.md)和[第三方说明](../THIRD_PARTY_NOTICES.md)。
