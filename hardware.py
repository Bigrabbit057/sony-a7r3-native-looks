"""Identity-only USB adapter. No shell, property writes, ELF upload or install.

Device().read() explicitly opens a bounded Senser diagnostic session and returns
only public identity/status. USB service entry/exit is transient; this does not
mean USB communication itself is passive. No access occurs at import or init.
The private fingerprint stays in this instance; never send it to the web UI.
This release always returns compatible=False, installation='unverified'.
"""
import hashlib
import json
import os
from pathlib import Path

from hardware_lock import usb_lock

SCOPE = dict(model='ILCE-7RM3', firmware='3.10', region='CX62001_CN2')


class HardwareError(RuntimeError):
    pass


def _driver_check():
    if os.name != 'nt':
        raise HardwareError('实机 USB 读取目前只支持 Windows。')
    library = Path(os.environ.get('SystemRoot', 'C:/Windows')) / 'System32/libusb0.dll'
    if not library.is_file():
        raise HardwareError('未找到 libusb-win32 驱动，请先按说明为相机安装匹配的 USB 驱动。')
    try:
        from usb.backend import libusb0
        backend = libusb0.get_backend(find_library=lambda name: str(library) if name == 'libusb0' else None)
    except (ImportError, OSError) as exc:
        raise HardwareError('无法加载 USB 驱动接口，请检查程序与 libusb-win32 驱动位数。') from exc
    if backend is None:
        raise HardwareError('无法加载 libusb-win32，请检查驱动安装及 32/64 位是否匹配。')
    return backend


def _read_transport(callback):
    # Lazy import prevents dependency import/build hooks from initiating USB.
    from transport_vendor.read_session import read_identity
    return read_identity(callback)


class Device:
    def __init__(self):
        self._fingerprint = None

    def read(self):
        self._fingerprint = None
        received = None
        fingerprint = None

        def identity_callback(raw):
            nonlocal received, fingerprint
            if received is not None:
                raise HardwareError('同一连接重复返回机身身份，已停止。')
            if type(raw) is not dict or set(raw) != {'model', 'firmware', 'region', 'serial'}:
                raise HardwareError('机身身份读取不完整，未核对配方。')
            ident = {key: raw[key] for key in SCOPE}
            if ident != SCOPE or any(type(v) is not str for v in ident.values()):
                raise HardwareError('当前机身不受支持：仅支持 ILCE-7RM3、固件 3.10、CX62001_CN2。')
            serial = raw['serial']
            if type(serial) is not str or not serial or len(serial) > 64:
                raise HardwareError('无法读取有效机身身份，未核对配方。')
            fingerprint = hashlib.sha256((json.dumps(ident, sort_keys=True) + '|' + serial).encode()).hexdigest()
            received = ident

        try:
            with usb_lock():
                _driver_check()
                _read_transport(identity_callback)
        except HardwareError:
            raise
        except Exception as exc:
            # Do not expose third-party stdout, serial numbers or raw responses.
            raise HardwareError('USB 身份读取未完成；请确认相机正常、海量存储模式及驱动，连接服务已尝试退出。') from exc
        if received is None:
            raise HardwareError('未找到相机，请检查海量存储模式、USB 数据线和驱动。')
        self._fingerprint = fingerprint
        return dict(**received, compatible=False, state_label='机身身份已读取，配方尚未核对',
                    installation='unverified', slots=[], boot_state='未核对',
                    reason='只完成身份读取，完整配方与安装前像尚未核对',
                    message='USB 身份读取不等于配方或断电重建核对；当前版本尚未接通完整安装。')
