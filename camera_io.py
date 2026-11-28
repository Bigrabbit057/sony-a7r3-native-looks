"""Bounded installer transport, adapted from GPL-3.0-only Creative Studio.

Importing this module never opens USB. Session.run is an explicit local caller
operation; no shell/addresses are exposed to the browser. Journals are PRIVATE.
"""
import hashlib, io, json, os, re, time, uuid
from datetime import datetime, timezone
from pathlib import Path
from hardware import SCOPE, _driver_check
from hardware_lock import usb_lock

SCRIPT='/usr/bin/startBTCore.sh'
def require(ok,message):
    if not ok: raise RuntimeError(message)
def lines(raw): return raw.replace(b'\r',b'').splitlines()
def path_ok(path):
    require(type(path) is str and bool(re.fullmatch(r'/(?:setting|tmp_bt|usr|proc|dev)/[A-Za-z0-9_./-]+',path)) and '..' not in path.split('/'), 'Unapproved internal path')
    return path

class Terminal:
    def __init__(self,camera,backend,path):self.camera=camera;self.backend=backend;self.path=path;self.sequence=0;self.enabled=False
    def receive(self,seconds=12,marker=None):
        raw=bytearray();end=time.monotonic()+seconds
        while time.monotonic()<end and len(raw)<131072:
            raw.extend(self.camera.dev.readTerminal());normalized=b'\n'+bytes(raw).replace(b'\r',b'')
            if marker:
                needle=('\n'+marker+'\n').encode()
                if needle in normalized and b'/usr/share/app # ' in normalized.split(needle,1)[1]:return bytes(raw)
            elif raw.endswith(b'/usr/share/app # '):return bytes(raw)
            time.sleep(.01)
        if marker:raise RuntimeError('终端未确认完成；停止操作，不能假定命令没有执行')
        return bytes(raw)
    def open(self):
        self.receive(1);self.camera.setTerminalEnable(False)
        # The enable request may reach the camera even if its response fails.
        # Mark intent first so Session's finally still attempts disable.
        self.enabled=True;self.camera.setTerminalEnable(True)
        require(b'built-in shell (ash)' in self.receive(4),'相机终端身份不符')
        self.mounts()
    def close(self):
        if self.enabled:self.camera.setTerminalEnable(False);self.enabled=False
    def command(self,label,command,expected=None,timeout=12):
        require(bool(re.fullmatch(r'[A-Za-z0-9_-]+',label)), 'Invalid journal label')
        self.sequence+=1;marker='CSSTUDIO_END_'+str(self.sequence)
        require(len(command)<850 and not any(c in command for c in '\r\n\0') and command.isascii(),'非法内部命令')
        self.camera.dev.writeTerminal((command+'; echo '+marker+'\n').encode('ascii'))
        raw=self.receive(timeout,marker);(self.path/(str(self.sequence)+'-'+label+'.bin')).write_bytes(raw)
        if expected:require(expected.encode() in lines(raw),'相机核对失败：'+label)
        return raw
    def mounts(self,mode='ro'):
        raw=self.command('mounts','cat /proc/self/mountinfo');rows=[]
        for line in lines(raw):
            p=line.decode('ascii',errors='replace').split()
            if len(p)<10 or not p[0].isdigit() or '-' not in p:continue
            i=p.index('-');rows.append(dict(target=p[4],options=p[5].split(','),source=p[i+2],fs=p[i+1],super=p[i+3].split(',')))
        u=[x for x in rows if x['target']=='/usr'];s=[x for x in rows if x['target']=='/setting'];r=[x for x in rows if x['target']=='/tmp_bt']
        require(len(u)==len(s)==len(r)==1,'挂载点不唯一')
        require(u[0]['source']=='/dev/nflasha15' and u[0]['fs']=='ext2' and mode in u[0]['options'] and mode in u[0]['super'] and 'relatime' in u[0]['options'],'/usr 挂载不匹配')
        require(s[0]['source']=='/dev/nflasha2' and s[0]['fs']=='vfat' and 'rw' in s[0]['options'],'/setting 不匹配')
        require(r[0]['fs']=='tmpfs' and 'rw' in r[0]['options'],'RAM 挂载不匹配')
        require(not any(x['target']==SCRIPT for x in rows),'存在未知启动文件覆盖')
        return rows
    def exists(self,path):
        path_ok(path)
        raw=self.command('exists',f'if [ -e {path} ] || [ -L {path} ]; then echo CS_EXISTS; fi')
        return b'CS_EXISTS' in lines(raw)
    def regular(self,path):path_ok(path);self.command('regular',f'[ -f {path} ] && [ ! -L {path} ] && echo CS_REGULAR','CS_REGULAR')
    def read(self,path):
        path_ok(path)
        self.regular(path);out=io.BytesIO();self.backend.readFile(path,out);return out.getvalue()
    def put(self,path,data):
        path_ok(path)
        require(not self.exists(path),'目标已存在：'+path);require(len(data)%512!=0,'USB 长度边界')
        self.backend.writeFile(path,io.BytesIO(data));require(self.read(path)==data,'上传读回不符：'+path)
    def replace(self,path,expected,data):
        path_ok(path)
        require(self.read(path)==expected,'替换原值不符：'+path)
        self.put(path+'.next',data)
        self.command('replace',f'/bin/busybox mv {path}.next {path} && /bin/busybox sync && echo CS_REPLACED','CS_REPLACED')
        require(self.read(path)==data,'替换读回不符')
    def delete(self,path,expected):
        path_ok(path)
        require(self.read(path)==expected,'删除原值不符');self.camera.deleteFile(path);require(not self.exists(path),'删除未确认')
    def mkdir(self,path):
        path_ok(path)
        require(not self.exists(path),'目录已存在')
        self.command('mkdir',f'/bin/busybox mkdir -m 700 {path} && echo CS_CREATED','CS_CREATED')
    def boot_id(self):
        rows=[x for x in lines(self.command('boot-id','cat /proc/sys/kernel/random/boot_id')) if re.fullmatch(rb'[a-f0-9-]{36}',x)]
        require(len(rows)==1,'无法确认启动身份');return rows[0].decode()
    def ticks(self,pid):
        require(type(pid)==int and 1<pid<65536,'非法进程号')
        raw=self.command('process',f'if [ -f /proc/{pid}/stat ]; then cat /proc/{pid}/stat; fi')
        found=[x for x in lines(raw) if x.startswith(str(pid).encode()+b' (')]
        return int(found[0].split(b') ',1)[1].split()[19]) if len(found)==1 else None
    def pid(self,path):
        raw=self.read(path).strip();require(bool(re.fullmatch(rb'[1-9][0-9]{0,4}',raw)),'进程文件无效');return int(raw)
    def md5(self,path):
        path_ok(path)
        self.regular(path);raw=self.command('hash',f'/bin/busybox md5sum {path}',timeout=30)
        found=re.findall(rb'^([0-9a-f]{32})\s+'+re.escape(path.encode())+rb'\s*$',raw.replace(b'\r',b''),re.M)
        require(len(found)==1,'无法核对文件哈希：'+path);return found[0].decode()
    def hardware(self):
        for name,md5 in [('/usr/lib/viewUnified2.so','642ec1fe93e49f02fe19f4455bd429b8'),('/usr/share/app/string_simplifiedchinese.uxc','a93646cb3495574c92ccc31be6b83544'),('/usr/bin/bk.elf','906081a186bdd76caa4df7bf6b33f2eb')]:
            require(self.md5(name)==md5,'相机文件版本不匹配：'+name)
        require(self.ticks(158)==125,'原厂 UI 进程布局不匹配')
        # The camera file-control API returns empty data for procfs maps
        # (reported file size is zero). Read this bounded pseudo-file through
        # the terminal and keep its completed output in the operation journal.
        maps=self.command('ui-maps','cat /proc/158/maps').replace(b'\r',b'')
        # The hook/table resides only in viewUnified2. Language resources can
        # move after startup and are never addressed by the six-slot hook.
        for pattern in [rb'^151d6000-15a09000 r-xp 00000000 .* /usr/lib/viewUnified2\.so$',rb'^15a10000-15c1f000 rw-p 00832000 .* /usr/lib/viewUnified2\.so$']:
            require(re.search(pattern,maps,re.M) is not None,'内存映射不匹配，拒绝写入')


class Session:
    """Exclusive, journalled service lifetime; opens only on explicit run()."""
    def __init__(self, data, progress=lambda message: None):
        self.data = Path(data).resolve()
        self.progress = progress

    def run(self, label, callback):
        require(bool(re.fullmatch(r'[a-z0-9-]{1,48}', label)), 'Invalid operation label')
        path = self.data / 'backups' / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ-') + label)
        path.mkdir(parents=True)
        def record(event, details):
            row = dict(at=datetime.now(timezone.utc).isoformat(), event=event, details=details)
            with (path / 'journal.jsonl').open('a', encoding='utf-8') as f:
                f.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + '\n')
                f.flush()
                os.fsync(f.fileno())
        entered = False
        def connected(camera, backend, props):
            nonlocal entered
            require(not entered, 'Repeated service callback')
            entered = True
            identity = dict(model=props.getProp('modelName'), firmware=props.getProp('firmwareVersion'),
                            region=props.getProp('backupRegion'))
            require(identity == SCOPE, 'Only ILCE-7RM3 3.10 CX62001_CN2 is supported')
            serial = props.getProp('serialNumber')
            require(type(serial) is str and 0 < len(serial) <= 64, 'Missing body identity')
            fingerprint = hashlib.sha256((json.dumps(identity, sort_keys=True) + '|' + serial).encode()).hexdigest()
            record('identity_checked', dict(identity=identity, fingerprint=fingerprint))
            terminal = Terminal(camera, backend, path)
            primary = None
            try:
                terminal.open()
                terminal.hardware()
                return callback(camera, backend, identity, fingerprint, terminal, path, record)
            except BaseException as exc:
                primary = exc
                raise
            finally:
                try:
                    terminal.close()
                except BaseException as cleanup:
                    details = dict(error=type(cleanup).__name__, message=str(cleanup),
                                   terminal_disabled_confirmed=False)
                    if primary is not None:
                        details['primary_error'] = type(primary).__name__ + ': ' + str(primary)
                    try:
                        record('terminal_close_failed', details)
                    except BaseException as journal_error:
                        if hasattr(cleanup, 'add_note'):
                            cleanup.add_note('Cleanup failure journal also failed: ' + repr(journal_error))
                    if primary is None:
                        raise
                    if hasattr(primary, 'add_note'):
                        primary.add_note('Terminal disable NOT confirmed: ' + repr(cleanup))
                else:
                    try:
                        record('terminal_closed', {})
                    except BaseException as journal_error:
                        if primary is None:
                            raise
                        if hasattr(primary, 'add_note'):
                            primary.add_note('Terminal-close journal failed: ' + repr(journal_error))
        self.progress('正在读取相机并核对连接环境…')
        with usb_lock():
            _driver_check()
            from transport_vendor.read_session import run_session
            try:
                result = run_session(connected)
                require(entered, '未找到相机，请检查海量存储模式和 USB 驱动。')
            except BaseException as exc:
                try:
                    record('session_failed', dict(error=type(exc).__name__, message=str(exc),
                                                  notes=getattr(exc, '__notes__', [])))
                except BaseException as journal_error:
                    if hasattr(exc, 'add_note'):
                        exc.add_note('Session failure journal also failed: ' + repr(journal_error))
                raise
            record('service_exit_requested', {})
        return result
