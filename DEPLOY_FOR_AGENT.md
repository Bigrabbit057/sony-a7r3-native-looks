# 给 Agent 的 A7R III C3 部署说明

面向协助机主操作的 Agent。使用仓库根目录和 PowerShell，一次只执行一个阶段，先核对结果，再继续。当前版本提供 **Standard、五款社区风格、USER COLOR、GOLD 200**。

> **机主可以把这段话和仓库地址一起发给 Agent**
>
> 请阅读 DEPLOY_FOR_AGENT.md，先在电脑上验证七槽配方和源码。告诉我哪些步骤不需要相机，哪些需要我操作。接线后只读取身份，说明本机是否满足参考条件。涉及写入前要有这台相机自己的备份、已验证的适配工具和恢复方案，并先告诉我具体改动。工具缺失时停在对应阶段，保留核对结果，不要用历史双槽安装器替代。

## 先判断能走到哪一步

| 手上有什么 | 能做什么 | 到哪里停 |
| --- | --- | --- |
| 公开源码和 Python 3.10+ | A，打包、验证六款固定风格及一个示例槽 | 可独立完成，无需 USB |
| 另有 ARM 工具链 | B，编译菜单、控制器和成像后端 | 编译成功只证明与公开版的构建参考一致 |
| Windows、可用的驱动和机主接好的相机 | C，读取型号、固件和区域 | **只拿到公开仓库的新机，到此停止** |
| 已有本机读回的配方文件 | D，断开相机后比较本地副本 | 可判断文件是否相同，无法判断菜单是否运行 |
| 已在其他受控流程中完成部署的参考机 | E，检查日常使用和恢复 | 仅记录实际完成的项目 |

本仓库没有面向其他机身的完整备份采集、C3 首装、升级、回退或运行状态读回入口。根目录应用、`install_first`、旧 Windows 安装器和历史标签只覆盖早期双槽工作。源码 ZIP、编译目录和配方数据都不能直接放入 SD 卡完成安装。**不要为了继续而删除校验、借用另一台相机的备份或自行尝试未知写入。**

## A · 在电脑上验证配方

先读 [项目范围](README.md)、[C3 构建说明](c3-menu/README.md) 和[配方来源](docs/C3_FITTING.md)。记录当前提交。若已有工作区存在修改，保留原件并说明实际测试的版本。

```powershell
git rev-parse HEAD
git status --short
python --version
python -B c3-menu/build.py --recipes-only
if ($LASTEXITCODE -ne 0) { throw 'Recipe build failed' }
python -B c3-menu/verify_bank.py c3-menu/build/recipes-only/recipes.bin
if ($LASTEXITCODE -ne 0) { throw 'Recipe verification failed' }
```

期望 `matches` 为 true，`different_slots` 为空，长度 16,448 字节，SHA-256 与 [公开构建参考](c3-menu/reference/accepted-artifacts.json) 的 `recipe_sha256` 一致。不要复用执行失败前留下的报告。

如需更换第六格，先单独生成本地副本。以下用公开 RVP 演示，实际使用时把变量换成机主提供的已拟合 JSON。不要把私人文件提交到仓库。

```powershell
$recipe = 'c3-menu/recipes/rvp.json'
python -B c3-menu/build.py --recipes-only --user-recipe $recipe
if ($LASTEXITCODE -ne 0) { throw 'Local recipe build failed' }
python -B c3-menu/verify_bank.py c3-menu/build/recipes-only/user/recipes.bin --user-recipe $recipe
if ($LASTEXITCODE -ne 0) { throw 'Local recipe verification failed' }
```

输入需有 `native_matrix`、`grid_absolute` 和 `gamma_u10`。只接受 [C3 构建说明](c3-menu/README.md) 列出的两种结构。使用 `--user-recipe` 只替换第六格，不能覆盖 Standard 或 Gold 200。只接到“检查配方”的任务时，在这里收工即可。

## B · 可选的 ARM 编译

参考环境为 GNU ARM Embedded 4.8.3 2014q1。先定位机主现有的 `arm-none-eabi-gcc`、`ld` 和 `objcopy`，示例路径按本机修改。在干净的工作目录使用独立虚拟环境，已有合适环境时可直接使用。

```powershell
python -m venv .venv
$py = '.\.venv\Scripts\python.exe'
$arm = 'C:/tools/gcc-arm-none-eabi-4.8.3-2014q1/bin'
& $py -m pip install -r c3-menu/requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Build dependencies missing' }
& $py -B c3-menu/build.py --toolchain-bin $arm
if ($LASTEXITCODE -ne 0) { throw 'ARM build failed' }
& $py -B c3-menu/verify_bank.py c3-menu/build/recipes.bin
if ($LASTEXITCODE -ne 0) { throw 'Unexpected recipe bank' }
& $py -B -m unittest discover -s c3-menu/tests -v
if ($LASTEXITCODE -ne 0) { throw 'C3 tests failed' }
```

检查这一次的 `c3-menu/build/build-report.json`。未自定义时，`camera_accessed`、`user_override`、`boot_built` 均为 false。`matches_accepted_runtime` 中的 `ui.so`、`backend.ko`、`control.elf` 和 `recipes.bin` 都应为 true。若产物比较测试显示 skipped，记录原因，不能算通过。默认构建通过后，才另用 `--user-recipe` 和相同工具链生成 `build/user/`，再对该目录下的配方文件执行同输入核对。

完整引导编译另需与本机资料匹配的 28 块校验数据。只有已经合法持有本机校验文件的维护者才具备该条件，参阅[引导构建的边界](c3-menu/README.md#引导构建的边界)。哈希清单无法还原文件。构建中间文件可能包含机身数据，留在本地。

## C · 机主在场时读取身份

此阶段可独立于 ARM 编译执行。先确认机主希望访问 USB。相机保持供电，使用海量存储模式和数据线，只接一台，退出会占用 USB 的软件。先核对已有 [Windows USB 驱动](docs/USB_DRIVER.md)。普通模式已有 `054C:0BEF`、`054C:0BFF` 的项目记录，诊断模式可见 `054C:0336`。设备编号只能辅助排查，不要自动改驱动、改其他 USB 设备或关闭系统保护。

先准备 Python 依赖并跑模拟测试。若未执行 B，先创建虚拟环境。

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install pyusb==1.3.1 pycryptodomex==3.24.1
if ($LASTEXITCODE -ne 0) { throw 'USB dependencies missing' }
& $py -B -m unittest discover -s tests -p test_hardware.py -v
if ($LASTEXITCODE -ne 0) { throw 'Mock identity tests failed' }
```

**只有以下命令实际访问相机**，会短暂切换诊断服务。它使用 [hardware.Device.read](hardware.py) 读取身份，不上传程序或写入配方。一次只开一个会话。

```powershell
& $py -B -X utf8 -c "from hardware import Device; import json; print(json.dumps(Device().read(), ensure_ascii=False, indent=2))"
if ($LASTEXITCODE -ne 0) { throw 'Identity read failed' }
```

仅当型号 `ILCE-7RM3`、固件 `3.10`、区域 `CX62001_CN2` 全匹配时，记录“身份符合参考条件”。即使成功，仍应保留 `compatible=false` 和 `installation=unverified`。A7R IIIA、其他固件或区域不在本次范围内。没有回应、服务退出不确定或机型不匹配时，记录失败阶段并停止，不并行重试。不要公开序列号、设备指纹或原始日志。

**执行到这里，只有公开工具的 Agent 应向机主报告“身份已核对，未改机身，尚缺同机备份、受控部署和回退入口”。** 若身份读取也未完成，明确写出失败原因。

## D · 已有部署资料时的核对和回退条件

这部分供维护已有环境的人使用，不提供写入命令。缺少任一必要条件就保留当前机身状态。

1. **核对原状。** 区分原厂、旧双槽、已有 C3 和中断状态。用当前机身的记录核对原生颜色、启动组件、进程与当前加载版本。设备断开或重启后，旧状态不再证明当前运行情况。
2. **备份。** 保存本机原始配置、颜色源、所需分区和所有将变更文件的原始内容。确认能读回、校验并恢复到这一次更新前的版本。旧五款或六款的恢复工具不能代替七槽版的回退。
3. **判定变更范围。** 首装需要已验证的 CC/RVP 重建基础、机型校验和临时试用流程。已有相同七槽程序时，单独换配方也要同步核对持久配方、启动校验和当前菜单读取的副本。只换一个文件可能导致下次开机加载失败。
4. **独立验收。** 由适配本机的工具完成操作并读回，再用本仓库核对已保存的文件。不要把相机文件名、电脑构建结果或拍摄调用计数当作加载成功的证据。

```powershell
python -B c3-menu/verify_bank.py "D:/camera-backup/persistent/recipes.bin" --user-recipe $recipe
python -B c3-menu/verify_bank.py "D:/camera-backup/running/recipes.bin" --user-recipe $recipe
```

用实际保存路径和本人输入，保持默认公开示例时去掉 `--user-recipe $recipe`。两份均应返回 0。若写入过程中断，保留供电、现场和日志，先确定哪些步骤已执行，禁止盲目重试。回退只恢复本次同机备份中已核实的内容。Standard 只关闭效果，取电池不会撤销持久文件。

## E · 有运行中的 C3 时怎样试拍

确认 USB 会话结束，再请机主拔线。只在已经部署的机身上进行。拍摄模式下原厂 C3 设为“未设定”，照片 M 档、sRGB、PP 关、DRO 关，Standard 的对比度、饱和度、锐度为 0，固定曝光和白平衡。

1. 按 C3，确认 Standard 向上可到 GOLD 200。中键选择，等到 `GOLD 200 SELECTED` 后拍一张，回放，再试 USER COLOR 和 Standard。每次等处理及写卡结束。若出现 `UNCONFIRMED - CHECK`，不要假定选择已生效。
2. 普通关机再开，单独确认 C3 和方向键。若需检查冷启动，先正常关机，等写卡灯灭且机身完全停下，再取下电池约 10 秒。开机先不操作，听到三声后再多等约 15 秒试 C3。参考机重建曾用约 47 秒，时间仅供参考。
3. 三声只对应底层重建。C3 无响应时先保留这次启动记录，区分“菜单没有加载”和“已加载但按键没有恢复”。参考机曾有一次 `ui-failed-38`，第二次冷启动成功，具体原因未确定。不要直接重置自定义按键或连续断电。

## 结束时交给机主的记录

按实际完成的阶段简短说明。记录代码提交、默认或本地配方、配方文件校验值、离线测试及跳过项、是否访问 USB、是否写入、备份与恢复范围。分开写清持久文件、运行副本、普通开关机、冷启动和机主实拍结果。没有做的项目标为未验证。
