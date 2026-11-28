"""Windows process-wide camera mutex; importing/constructing does not open USB."""
import contextlib
import ctypes
import os


@contextlib.contextmanager
def usb_lock():
    if os.name != 'nt':
        raise RuntimeError('实机 USB 读取目前只支持 Windows。')
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.ReleaseMutex.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    # Share the old desktop tool's lock: two tools must not own one camera.
    handle = kernel.CreateMutexW(None, False, 'Local\\A7R3CreativeStudioUSB-v1')
    if not handle:
        raise RuntimeError('无法建立相机独占连接，请稍后重试。')
    acquired = False
    try:
        status = kernel.WaitForSingleObject(handle, 0)
        if status not in (0, 0x80):
            raise RuntimeError('其他相机工具正在使用 USB，请等待它结束后再读取。')
        acquired = True
        if status == 0x80:
            raise RuntimeError('上次相机连接意外结束，请确认相机正常后重新读取。')
        yield
    finally:
        if acquired:
            kernel.ReleaseMutex(handle)
        kernel.CloseHandle(handle)
