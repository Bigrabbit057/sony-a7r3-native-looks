# 已实测冷启动逻辑的公开源码

这里保留研究机当前版本的 worker、runner、bridge、固定设置检查和原创启动器。与原程序逐字节核对，不为公开版另改重建时机、提示音或成功条件。

**这个目录不是安装包。** 真正的执行包还需要通过 `native_templates` / `ui_templates` 从已校验的本机材料填充比较守卫，且要求完整 CC/RVP 配方主体及槽位设置已经装好。`runtime_package.assemble()` 只离线组合并核对版本，不上传或执行。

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
