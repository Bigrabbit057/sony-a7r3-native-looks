"""Local Native Looks UI. --demo is entirely synthetic and never imports USB.

The real install adapter is enabled only by the explicit development acceptance
entry; default and inspect modes remain read-only. No endpoint accepts
shell commands, paths, memory addresses or arbitrary recipe data.
SPDX-License-Identifier: GPL-3.0-only
"""
from __future__ import annotations

import argparse
import copy
import hmac
import json
import os
from pathlib import Path
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
import webbrowser

VERSION = '0.1.0-dev'
ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
UNAVAILABLE = '当前开发版可读取相机，安装和卸载尚未开放。'


class DemoDevice:
    """UI fixture only: no hardware or filesystem calls."""
    def __init__(self):
        self.camera = dict(identity=dict(model='ILCE-7RM3', firmware='3.10', region='CX62001_CN2'),
                           installation='stock', compatible=True, reason='',
                           state_label='模拟原厂相机', slots=[], boot_state='未安装')

    def read(self):
        return copy.deepcopy(self.camera)

    def execute(self, operation):
        installed = operation == 'install'
        self.camera.update(installation='native-looks-demo' if installed else 'stock',
                           slots=[dict(slot=1, name='CC'), dict(slot=2, name='RVP')] if installed else [],
                           state_label='模拟双槽已配置' if installed else '模拟原厂相机',
                           boot_state='演示状态；未经真实冷启动' if installed else '未安装')
        return '演示操作完成，没有访问或修改相机。'


class Studio:
    def __init__(self, data, demo=False, inspect=False, acceptance=False):
        if sum(bool(v) for v in (demo, inspect, acceptance)) > 1:
            raise ValueError('演示、只读检查和安装验收模式不能同时启用。')
        self.data = Path(data).resolve()
        self.data.mkdir(parents=True, exist_ok=True)
        self.demo = demo
        self.acceptance = acceptance
        self.lock = threading.RLock()
        self.device = DemoDevice() if demo else None
        if not demo and (inspect or acceptance):
            from installer_device import Device
            self.device = Device(self.data, self.event)  # No device access at construction.
        elif not demo:
            from hardware import Device
            self.device = Device()  # No USB access until the user clicks read.
        self.busy = False
        self.job = 0
        self.message = ('安装验收模式：先读取，再预览确认。安装会修改配方和持久启动组件。' if acceptance
                        else '界面演示不会连接相机。' if demo else UNAVAILABLE)
        self.error = ''
        self.camera = None
        self.preview = None
        self.result = None
        self.events = []
        self.shutdown = None
        self._expires = 0.0

    def event(self, message):
        with self.lock:
            row = dict(at=time.strftime('%H:%M:%S'), message=message)
            # A log write failure is visible; never report an unrecorded write.
            with (self.data / 'ui-events.jsonl').open('a', encoding='utf-8') as f:
                f.write(json.dumps(row, ensure_ascii=False) + '\n')
            self.events.append(row)
            self.events = self.events[-100:]
            self.message = message

    def state(self):
        with self.lock:
            return copy.deepcopy(dict(demo=self.demo, acceptance=self.acceptance,
                                      write_enabled=self.acceptance, busy=self.busy, message=self.message,
                                      error=self.error, job=self.job, camera=self.camera,
                                      preview=self.preview, events=self.events, result=self.result))

    def start_job(self, fn):
        self.busy = True
        self.job += 1
        self.error = ''
        self.result = None
        def run():
            try:
                result = fn()
                with self.lock:
                    self.result = result
            except Exception as exc:
                with self.lock:
                    self.error = str(exc)
                    self.message = '操作未完成；请查看提示。'
            finally:
                with self.lock:
                    self.busy = False
        threading.Thread(target=run, daemon=True).start()
        return dict(job=self.job)

    def action(self, action, payload):
        if not isinstance(payload, dict):
            raise ValueError('请求格式不正确')
        with self.lock:
            if self.busy:
                raise ValueError('操作进行中，请等待完成')
            if action == 'shutdown':
                if self.shutdown:
                    threading.Thread(target=self.shutdown, daemon=True).start()
                return dict(message='本机工具已退出')
            if action == 'open_logs':
                if os.name == 'nt':
                    os.startfile(str(self.data))
                return dict(message=str(self.data))
            if action not in ('read', 'preview', 'execute'):
                raise ValueError('未知操作')
            if not self.demo and not self.acceptance and action != 'read':
                raise ValueError(UNAVAILABLE)
            if action == 'read':
                self.preview = None
                self.camera = None
                def read():
                    self.event('开始演示检查。' if self.demo else '正在读取相机，请保持连接；本次不修改配方。')
                    camera = self.device.read()
                    if not self.demo:
                        camera = dict(camera, identity={k: camera[k] for k in ('model', 'firmware', 'region')},
                                      compatible=self.acceptance and camera.get('compatible') is True)
                        camera['can_install'] = camera['compatible'] and camera['installation'] == 'factory'
                        camera['can_uninstall'] = camera['compatible'] and camera['installation'] == 'installed'
                    with self.lock:
                        self.camera = camera
                    self.event('演示：读取完成，没有访问 USB。' if self.demo else camera['message'])
                    return dict(message=self.message)
                return self.start_job(read)
            if action == 'preview':
                operation = payload.get('operation')
                if operation not in ('install', 'uninstall'):
                    raise ValueError('请选择安装或卸载')
                if not self.camera or not self.camera['compatible']:
                    raise ValueError('请先连接并检查相机')
                if self.acceptance:
                    self.preview = None  # A rejected replacement preview invalidates the previous one.
                    if not self.camera.get('can_' + operation):
                        raise ValueError('当前状态不支持此操作；研究版不能作为原厂安装或本版本卸载。')
                    try:
                        details = self.device.preview(operation)
                    except (RuntimeError, ValueError, OSError) as exc:
                        raise ValueError(str(exc)) from exc
                    self.preview = dict(details, token=secrets.token_urlsafe(24), operation=operation)
                    self._expires = time.monotonic() + 600
                    return dict(preview=copy.deepcopy(self.preview))
                if operation == 'uninstall' and self.camera['installation'] == 'stock':
                    raise ValueError('当前没有本工具安装的组件')
                install = operation == 'install'
                self.preview = dict(token=secrets.token_urlsafe(24), operation=operation,
                                    title='演示：安装 / 修复 CC 与 RVP' if install else '演示：卸载并恢复',
                                    changes=['模拟备份当前状态', '模拟槽 1 CC、槽 2 RVP 和自动重建'] if install else
                                            ['模拟检查同机备份', '模拟停用重建并恢复安装前状态'],
                                    warnings=['仅演示界面，不会修改真实相机，也不证明安装和冷启动已经通过。'],
                                    confirm_phrase='')
                self._expires = time.monotonic() + 600
                return dict(preview=copy.deepcopy(self.preview))
            p = self.preview
            if not p or payload.get('token') != p['token'] or time.monotonic() > self._expires:
                raise ValueError('计划已过期，请重新读取并预览')
            if payload.get('ack') is not True or payload.get('phrase', '') != p['confirm_phrase']:
                raise ValueError('请确认当前预览内容')
            operation = p['operation']
            self.preview = None  # A preview cannot be executed twice.
            def execute():
                if self.acceptance:
                    # Do not reopen USB automatically after an uncertain outcome.
                    # The workflow's fresh preimage check remains authoritative.
                    with self.lock:
                        self.camera = None
                    result = (self.device.install() if operation == 'install' else self.device.uninstall())
                    if not isinstance(result, dict) or result.get('ok') is not True:
                        if not isinstance(result, dict):
                            raise RuntimeError('安装器未返回有效结果；请保留记录，不要重复写入。')
                        message = ('操作未完成，需要检查恢复记录。' if result.get('needs_recovery')
                                   else '操作未完成；原值恢复结果请查看记录。')
                        with self.lock:
                            self.error = message + str(result.get('error', ''))
                        self.event(message)
                        return dict(result, message=message)
                    message = ('安装数据和启动文件已读回核对；冷启动与实拍仍需单独验收。'
                               if operation == 'install' else
                               '卸载数据已读回核对，已恢复本次安装前原值；请再检查机内菜单。')
                    self.event(message)
                    return dict(result, message=message)
                message = self.device.execute(operation)
                with self.lock:
                    self.camera = self.device.read()
                self.event(message)
                return dict(message=message)
            return self.start_job(execute)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, studio, port=0):
        self.studio = studio
        self.token = secrets.token_urlsafe(32)
        super().__init__(('127.0.0.1', port), Handler)
        self.origin = 'http://127.0.0.1:' + str(self.server_port)
        self.host = '127.0.0.1:' + str(self.server_port)
        studio.shutdown = self.shutdown


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass  # Never log the launch URL token.

    def reply(self, status, body, mime='application/json; charset=utf-8'):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def admit(self, api=False):
        if self.headers.get('Host') != self.server.host:
            self.reply(403, dict(error='Host 不匹配'))
            return False
        origin = self.headers.get('Origin')
        if origin is not None and origin != self.server.origin:
            self.reply(403, dict(error='只接受本机界面请求'))
            return False
        if api and not hmac.compare_digest(self.headers.get('X-Token', ''), self.server.token):
            self.reply(403, dict(error='会话已失效，请从程序重新打开界面'))
            return False
        return True

    def do_GET(self):
        path = urlsplit(self.path).path
        if not self.admit(path.startswith('/api/')):
            return
        if path == '/api/state':
            self.reply(200, self.server.studio.state())
            return
        files = {'/': ('index.html', 'text/html; charset=utf-8'),
                 '/index.html': ('index.html', 'text/html; charset=utf-8'),
                 '/style.css': ('style.css', 'text/css; charset=utf-8'),
                 '/app.js': ('app.js', 'text/javascript; charset=utf-8')}
        if path not in files:
            self.reply(404, dict(error='没有这个页面'))
            return
        name, mime = files[path]
        self.reply(200, (ROOT / 'static' / name).read_bytes(), mime)

    def do_POST(self):
        if not self.admit(True):
            return
        if self.path != '/api/action':
            self.reply(404, dict(error='没有这个接口'))
            return
        try:
            if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                raise ValueError('只接受 JSON')
            if self.headers.get('Transfer-Encoding'):
                raise ValueError('不支持分段请求')
            n = int(self.headers.get('Content-Length', '0'))
            if not 0 < n <= 8192:
                raise ValueError('请求大小不正确')
            self.connection.settimeout(5)
            raw = self.rfile.read(n)
            data = json.loads(raw)
            if not isinstance(data, dict) or set(data) - {'action', 'payload'}:
                raise ValueError('请求格式不正确')
            result = self.server.studio.action(data.get('action'), data.get('payload', {}))
            self.reply(200, result)
        except (ValueError, TypeError, OSError) as exc:
            self.reply(400, dict(error=str(exc)))


def main():
    p = argparse.ArgumentParser(description='Sony A7R III Native Looks — development preview')
    p.add_argument('--demo', action='store_true', help='Synthetic UI only; never connects USB')
    p.add_argument('--inspect', action='store_true', help='Development: fixed configuration inspection, writes disabled')
    p.add_argument('--installer-acceptance', action='store_true',
                   help='Explicit development acceptance: enable reviewed first-install and same-body uninstall')
    p.add_argument('--no-browser', action='store_true')
    p.add_argument('--port', type=int, default=0)
    p.add_argument('--data-dir', type=Path)
    args = p.parse_args()
    base = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'SonyA7R3NativeLooks'
    if sum((args.demo, args.inspect, args.installer_acceptance)) > 1:
        p.error('--demo, --inspect and --installer-acceptance are mutually exclusive')
    mode_dir = 'demo' if args.demo else 'installer-acceptance' if args.installer_acceptance else 'development'
    studio = Studio(args.data_dir or base / mode_dir, args.demo, args.inspect, args.installer_acceptance)
    server = Server(studio, args.port)
    url = server.origin + '/#token=' + server.token
    print(url, flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
