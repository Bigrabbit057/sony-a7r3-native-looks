# Windows 安装与恢复开发验收

**这是明确启用写入的开发验收入口，不是已公开交付的安装器。** 默认 `NativeLooksDeviceCheck.exe` 和 `--inspect` 仍然只读，不能与此模式同时使用。

从源码启动 `python installer_acceptance_app.py`，或明确构建：

```powershell
python build_windows_installer.py --acceptance --output C:\builds\native-looks-installer-acceptance-001
```

生成的文件名为 `NativeLooksInstallerAcceptance.exe`；普通构建仍生成 `NativeLooksDeviceCheck.exe`，不会替换旧包。构建后的实际 EXE 启动检查会禁止相机入口，只验证模块、资源、本机页面和未读取设备时拒绝写入预览。

准备相机为照片 M 挡、sRGB、原厂标准三项 0、PP 关闭，以 USB 海量存储接好。工具不会自动访问相机。点击读取，随后预览具体更改、确认一次再执行。操作串行进行；执行期间不能另起操作或退出工具。

首次安装只接受公开计划认可的原厂前像。旧研究版和未知状态不会被转换成原厂白名单；旧启动文件或旧目录存在时，安装事务仍会停止。安装会创建同机备份，双遍读取核对系统分区，再安装固定 CC/RVP、启动组件及启用标记。

卸载必须先读取、预览，找到这台相机的成功安装记录，并在执行时重新核对前像；不能根据名称或颜色看起来正常就卸载。默认验收记录在 `%LOCALAPPDATA%\SonyA7R3NativeLooks\installer-acceptance`，请完整保留。更换电脑时，不要只复制单个原值文件而遗漏同机成功事务记录。

执行后不会自动再次连接相机。成功提示仅表示本次数据与启动文件已读回，冷启动、手动切槽和拍照仍需单独验证。出现错误或 `needs_recovery` 时，保留记录并检查当前状态，不自动重复执行安装。

本验收版本没有研究版迁移按钮，也没有自动修复未知状态、任意配方导入或相机命令接口。
