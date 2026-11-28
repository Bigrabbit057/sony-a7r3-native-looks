"""Real-process startup acceptance; no driver loading or device enumeration."""
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import traceback
import http.client


def run(report, acceptance=False):
    result = dict(ok=False, frozen=bool(getattr(sys, 'frozen', False)), usb_calls=0,
                  camera_accessed=False, real_installation_enabled=acceptance)
    patches = []
    server = None
    thread = None
    def prohibited(*args, **kwargs):
        result['usb_calls'] += 1
        raise AssertionError('Startup smoke must not access USB')
    def replace(obj, name):
        patches.append((obj, name, getattr(obj, name)))
        setattr(obj, name, prohibited)
    try:
        # Runtime hooks have already run in a frozen executable. Import all the
        # wrappers they require, then block every device-entry path for the test.
        import usb.core
        import usb.backend.libusb0
        import usb.backend.libusb1
        import usb.backend.openusb
        replace(usb.core, 'find')
        for backend in (usb.backend.libusb0, usb.backend.libusb1, usb.backend.openusb):
            replace(backend, 'get_backend')
        import hardware
        import transport_vendor.read_session as transport
        import installer_device
        replace(hardware, '_driver_check')
        replace(transport, '_devices')
        replace(installer_device.Device, 'read')
        replace(installer_device.Device, 'install')
        replace(installer_device.Device, 'uninstall')
        from app import Studio, Server
        import native_templates
        import ui_templates
        import runtime_package
        for kind in ('apply', 'restore'):
            native_templates.template_info(kind)
        for action in ('read', 'apply', 'restore'):
            for slot in range(31, 36):
                ui_templates.template_info(f'{action}-{slot}')
        runtime_package.static_resources()
        with tempfile.TemporaryDirectory(prefix='native-looks-startup-') as data:
            studio = Studio(data, demo=False, inspect=not acceptance, acceptance=acceptance)
            server = Server(studio, 0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            # Direct loopback HTTP: no proxy lookup, outbound request or TLS
            # initialization is needed by this local-only application.
            def request(method, path, body=None, headers=None):
                client = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)
                try:
                    client.request(method, path, body=body, headers=headers or {})
                    response = client.getresponse()
                    return response.status, response.read()
                finally:
                    client.close()
            for path in ('/', '/style.css', '/app.js'):
                status, raw = request('GET', path)
                if status != 200 or not raw:
                    raise AssertionError('Missing packaged UI resource: ' + path)
            status, raw = request('GET', '/api/state', headers={'X-Token': server.token})
            if status != 200:
                raise AssertionError('State request failed')
            state = json.loads(raw)
            if state['demo'] or state['busy'] or state['camera'] is not None or state['job'] != 0:
                raise AssertionError('Startup unexpectedly initiated work')
            if state['write_enabled'] is not acceptance:
                raise AssertionError('Incorrect entry-point mode')
            # Verify the real HTTP write endpoint refuses an install preview.
            status, raw = request('POST', '/api/action',
                body=json.dumps(dict(action='preview', payload=dict(operation='install'))).encode(),
                headers={'X-Token': server.token, 'Content-Type': 'application/json'})
            if status != 400:
                raise AssertionError('Installation preview without a checked camera must be rejected')
            result.update(ok=True, http_ui=True, http_state=True, templates=True,
                          install_preview_rejected=True)
    except BaseException:
        result['error'] = traceback.format_exc()
    finally:
        if server is not None:
            if thread is not None:
                server.shutdown()
                thread.join(timeout=5)
            server.server_close()
        for obj, name, previous in reversed(patches):
            setattr(obj, name, previous)
        report = Path(report)
        # Only a complete report is visible; a pre-Python/runtime-hook failure
        # produces no marker and therefore cannot be mistaken for success.
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                dir=report.parent, prefix=report.name + '.', suffix='.tmp', delete=False) as f:
            pending = Path(f.name)
            json.dump(result, f, indent=2)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        os.replace(pending, report)
    return 0 if result['ok'] and result['usb_calls'] == 0 else 1
