# 开发与验证

Python 3.12，Windows x64。当前构建只生成界面预览，不生成真实相机安装器。

```text
python -m unittest discover -s tests -v
python app.py --demo
python -m pip install -r requirements-dev.txt
python build_windows.py --output dist/preview-001
```

输出目录必须不存在；构建不清空旧目录。`NativeLooksPreview.exe` 固定进入演示，不导入 USB。

源码中的 `planning.py` 只生成配方数据差分。`native_templates.py` 只在输入和输出哈希全部匹配时填充固定模板。两者都不连接相机；并不能合起来当作完整首装事务。

开发者重编 ARM 空数据模板时还需要 Keystone；运行 Windows 预览不需要它。模板源码与模板文件的对应关系可以用 `native_templates.build_template()` 检查。用研究机原值完成的回填等价验证只保留摘要，不公开原值。

## 发布前剩余条件

- 原厂首次装入的完整计划：数据、代码路由、槽位设置、名称、启动入口及严格逆向回退。
- 已识别旧组件迁移，未知版本拒绝覆盖。
- 本机原值采集与恢复程序模板填充，逐字节复核。
- 卸载后原厂行为、普通关机与拔电池恢复的设备验收。
- 所有真实运行依赖、第三方许可、对应源码及公开文件清单复核。

不要从研究目录递归打包，不要提交设备备份或照片。固定配方的数值、版本和来源应随变更记录；不能只替换一个 `.bin` 而不更新验证。
