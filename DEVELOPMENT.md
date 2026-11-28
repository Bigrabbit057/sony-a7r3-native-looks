# 开发与验证

Python 3.12，Windows x64。界面演示、只读检查和安装开发验收使用不同入口。当前没有已完成实机验收的正式安装发行包。

```text
python -m unittest discover -s tests -v
python app.py --demo
python -m pip install -r requirements-dev.txt
python build_windows.py --output dist/preview-001
python build_windows_installer.py --output dist/device-check-001
python build_windows_installer.py --acceptance --output dist/installer-acceptance-001
```

输出目录必须不存在；构建不清空旧目录。`NativeLooksPreview.exe` 固定进入演示，不导入 USB。`NativeLooksDeviceCheck.exe` 只能读取；`NativeLooksInstallerAcceptance.exe` 是显式启用安装/卸载的开发验收入口，不能当作已验证的公众安装器。构建后的冻结程序启动检查不访问 USB，也不代替实机事务验收。

源码中的 `planning.py` 只生成配方数据差分。`native_templates.py` 只在输入和输出哈希全部匹配时填充固定模板。两者都不连接相机；并不能合起来当作完整首装事务。

开发者重编 ARM 空数据模板时还需要 Keystone；运行 Windows 预览不需要它。模板源码与模板文件的对应关系可以用 `native_templates.build_template()` 检查。用研究机原值完成的回填等价验证只保留摘要，不公开原值。

## 发布前剩余条件

- 以原厂前置状态完成公开首次安装事务的真实验收：数据、代码路由、槽位设置、名称、启动入口及读回。
- 完成同机卸载和原值恢复，以及普通关机、拔电池后的新包验收。
- 记录新版只命名槽 1/2 的菜单、实际配方切换和照片证据。
- 固定通过验收的源码与资源版本，重新构建最终包，再核对所有依赖、许可、对应源码和公开文件清单。

旧研究版/Recipe Lab 迁移不属于首版承诺。相关识别代码不能被解释为公开首装入口会自动迁移；未知或非原厂组件仍停止处理。当前完成与未完成项目见 [验证范围](docs/VALIDATION.md)。

不要从研究目录递归打包，不要提交设备备份或照片。固定配方的数值、版本和来源应随变更记录；不能只替换一个 `.bin` 而不更新验证。
