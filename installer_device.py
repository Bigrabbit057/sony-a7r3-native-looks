"""Desktop fixed workflow adapter. No USB access at import or construction.

Public builds keep write controls disabled until the first-install/uninstall
acceptance checklist is satisfied. The methods here are the reviewed-workflow
integration surface, not a generic camera command API.
"""
import json
from pathlib import Path

from camera_io import Session
from capture import CaptureIO, summary
from private_backup import encode_snapshot
import first_install_plan


class Device:
    def __init__(self, data, progress=lambda message: None):
        self.data = Path(data)
        self.progress = progress
        self._snapshot = None
        self._backup = None

    def read(self):
        self._snapshot = None
        def connected(*context):
            adapter = CaptureIO(*context)
            try:
                adapter.initialize()
                first, repeat = adapter.capture(), adapter.capture()
                if first != repeat:
                    raise RuntimeError('相机状态在读取期间变化，请保持原厂标准后重新读取。')
                path = context[5]
                (path / 'snapshot.json').write_text(json.dumps(encode_snapshot(first)), encoding='utf8')
                result = summary(first)
                result['slots'] = [dict(slot=i + 1, name=n) for i, n in enumerate(result['slots'])]
                self._snapshot = first
                result['message'] = '已完成当前配置读回；没有改动配方、设置或启动文件。'
                result['reason'] = '' if result['compatible'] else '当前可能是研究版或其他版本；不会覆盖未知安装。'
                return result
            finally:
                adapter.cleanup()
        return Session(self.data, self.progress).run('desktop-read', connected)

    def preview(self, operation):
        if self._snapshot is None:
            raise RuntimeError('请先读取相机。')
        if operation == 'uninstall':
            from private_backup import load, load_color_sources
            from installer_transaction import rebind_for_restore
            self._backup = self._find_backup(self._snapshot['fingerprint'])
            saved, _, _ = load(self._backup, self._snapshot['fingerprint'])
            load_color_sources(self._backup, self._snapshot['fingerprint'])
            try:
                rebind_for_restore(saved, self._snapshot, self._snapshot)
            except first_install_plan.InstallPlanError as exc:
                preparation_errors = {
                    'requires direct Standard zero, sRGB and PP off',
                    'first install requires photo M',
                    'source is not native Standard/sRGB/zero',
                }
                if str(exc) not in preparation_errors:
                    raise
                raise RuntimeError(
                    '尚未开始卸载。请先拔掉 USB，将相机切到上方原厂“标准”'
                    '（不是自定义槽 CC/RVP），对比度、饱和度、锐度均为 0；'
                    '使用照片 M 挡、sRGB，关闭 PP。重新接回海量存储后，'
                    '先点“重新检查”，再点“卸载”。'
                ) from exc
            return dict(title='卸载 CC 与 RVP', changes=[
                '停用本版本自动重建', '按本机备份恢复颜色配置源、内存颜色数据、路由和槽 1/2 设置',
                '恢复安装前启动文件，保留当前曝光、白平衡等其他设置'],
                warnings=['卸载期间请保持连接与供电；未知状态会停止并保留备份。'], confirm_phrase='')
        if operation != 'install':
            raise RuntimeError('未知操作。')
        from private_backup import recipes
        first_install_plan.build_plan(self._snapshot, self._snapshot, recipes())
        return dict(title='安装 CC 与 RVP', changes=[
            '保存这台相机的设置、原值及完整系统分区备份',
            '安装独立槽 1 CC、槽 2 RVP，不包含白平衡联动',
            '安装冷启动重建与三次短提示；完成后手动标准→配方切换'],
            warnings=['仅限所列机型、固件和区域；持久化启动文件会修改，不能保证可救砖。'],
            confirm_phrase='')

    def install(self):
        if self._snapshot is None:
            raise RuntimeError('缺少本次读取，请重新检查相机。')
        expected = self._snapshot
        self._snapshot = None
        def connected(*context):
            from install_workflow import install_first
            adapter = CaptureIO(*context)
            try:
                adapter.initialize()
                if adapter.capture() != expected:
                    raise RuntimeError('机身、启动状态或设置已改变；请重新读取和预览。')
                camera, _, _, _, terminal, path, record = context
                return install_first(adapter, terminal, camera, path, self.progress, record)
            finally:
                if not adapter.uncertain:
                    adapter.cleanup()
        return Session(self.data, self.progress).run('first-install', connected)

    def _find_backup(self, fingerprint):
        from private_backup import load
        for path in sorted((self.data / 'backups').glob('*/installation-original.json'), reverse=True):
            journal = path.with_name('journal.jsonl')
            if not journal.is_file() or journal.stat().st_size > 32 * 1024 * 1024:
                continue
            try:
                rows = [json.loads(line) for line in journal.read_text(encoding='utf8').splitlines()]
                if not any(row.get('event') == 'installation_complete' and row.get('details', {}).get('ok') is True for row in rows):
                    continue
                load(path, fingerprint)
            except (ValueError, KeyError, TypeError, OSError):
                continue
            return path
        raise RuntimeError('未找到这台相机由本工具成功安装时保存的完整备份，不能执行卸载。')

    def uninstall(self):
        if self._snapshot is None or self._backup is None:
            raise RuntimeError('请先读取并预览卸载。')
        expected, backup = self._snapshot, self._backup
        self._snapshot = self._backup = None
        def connected(*context):
            from install_workflow import uninstall
            adapter = CaptureIO(*context)
            try:
                adapter.initialize()
                if adapter.capture() != expected:
                    raise RuntimeError('相机状态已改变，请重新读取和预览卸载。')
                return uninstall(adapter, context[4], backup, context[6])
            finally:
                if not adapter.uncertain:
                    adapter.cleanup()
        return Session(self.data, self.progress).run('uninstall', connected)
