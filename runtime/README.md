# 已实测冷启动逻辑的公开源码

这里基于研究机已实测的 worker、runner、bridge、固定设置检查和原创启动器。公开版将名称钩子限制为槽 1/2，槽 3–6 使用原厂名称，因此同步更新了名称目标及相关完整读回、文件校验哈希。重建时机、提示音和成功判定流程不变；这次新名称作用域仍需实机验证，不能称为整包与历史版本逐字节一致。

**这个目录不是安装包。** `runtime_inputs.derive(regions, kernel_regions, recipes)` 从已校验的 17 个本机对齐区域、7 个内核守卫片段和公开的两份配方，派生两个 native 与十个 UI helper 的填充输入，不要求预先拥有目标快照。代码和 UI 输入须为原厂原值；八个配方数据区域可为原厂或精确保留态。`runtime_package.assemble()` 再离线组合完整 18 文件并核对版本，不上传或执行。现场采集、进程身份和稳定性核对仍由安装器负责；冷重建运行前须已完成配方主体及槽位设置的首装。

填充后的程序会重新包含本机读取的原值，仅保存到使用者自己的备份/安装目录，不应上传 GitHub。

启动逻辑保留以下行为：

- 沿用蓝牙启动入口；不引入新的早期启动钩子。
- 在 `/tmp_bt` 内加锁，等待并分类已知冷态/目标态；未知状态停止。
- 已是完整目标态时不重复写入或响铃。
- 成功恢复并完整读回后请求三次短提示；尊重 Audio signals 设置。
- 不自动切换当前风格；恢复完成后由使用者手动“标准 → CC/RVP”。

`launcher/launch.elf` 是本项目的独立启动器，附完整 C、汇编入口和链接脚本，不含相机固件守卫。

原构建使用 GNU Arm Embedded 4.8.3（2014q1），编译命令：

```text
arm-none-eabi-gcc -march=armv7-a -marm -mfloat-abi=soft -ffreestanding -fno-builtin -fno-common -fno-pic -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -Os -nostdlib -Wall -Wextra -Werror -Wl,-T,link.ld -Wl,--build-id=none -Wl,-s -o launch.elf start.S launcher.c
```

在 `launcher` 目录构建；不要覆盖未知或正在使用的文件。期望 SHA-256：`1b1944d485463be54f13a9dc69b9ed6df8eaa2ca6bf1dc2a66bb6e91bd136f10`。
