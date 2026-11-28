"""Service lifetime adaptation of Sony-PMCA-RE commands/usb.py (MIT).

read_identity exposes only the fixed property-read result. run_session exposes
an explicitly invoked installer callback after entering the service; its caller
must validate identity before any mutation. Neither path enumerates at import.
"""
import time

from .pmca.usb import MscDevice
from .pmca.usb.sony import (SONY_ID_VENDOR, SonyMscExtCmdDevice, SonySenserDevice,
    SonySenserAuthDevice, SonySenserCamera, isSonyMscCamera, isSonyMscUpdaterCamera,
    isSonySenserCamera)
from .pmca.usb.driver.generic import GenericUsbDriver
from .pmca.platform.backend.senser import SenserPlatformBackend
from .pmca.platform.properties import PropertyInterface


def _devices():
    from .pmca.usb.driver.generic.libusb import MscContext, VendorSpecificContext
    found = []
    for cls in (MscContext, VendorSpecificContext):
        with cls() as context:
            for handle in context.listDevices(SONY_ID_VENDOR):
                if cls is MscContext:
                    driver = context.openDevice(handle)
                    if isSonyMscUpdaterCamera(handle):
                        raise RuntimeError('Camera is in updater mode')
                    if isSonyMscCamera(MscDevice(driver).getDeviceInfo()):
                        found.append(SonyMscExtCmdDevice(driver))
                elif isSonySenserCamera(handle):
                    found.append(SonySenserDevice(context.openDevice(handle)))
    return found


def _read_service(device, callback):
    if not isinstance(device.driver, GenericUsbDriver):
        raise RuntimeError('Senser requires libusb transport')
    auth = SonySenserAuthDevice(device.driver)
    primary = None
    try:
        auth.start()
        auth.authenticate()
        camera = SonySenserCamera(device)
        backend = SenserPlatformBackend(camera)
        backend.start()  # Existing readHasp handshake only; does not open terminal.
        props = PropertyInterface(backend)
        callback(dict(model=props.getProp('modelName'), firmware=props.getProp('firmwareVersion'),
                      region=props.getProp('backupRegion'), serial=props.getProp('serialNumber')))
    except BaseException as exc:
        primary = exc
        raise
    finally:
        # Callback rejection, read failure and success all release the service.
        _stop_service(auth, primary)


def _stop_service(auth, primary):
    try:
        auth.stop()
    except BaseException as cleanup:
        if primary is None:
            raise
        if hasattr(primary, 'add_note'):
            primary.add_note('Service exit NOT confirmed: ' + repr(cleanup))


def read_identity(callback, *, _service=None):
    """One read-only identity callback, service exit guaranteed once acquired.

    At most ten re-enumeration attempts, with 0.5-second waits after MSC -> Senser;
    USB calls have their own timeouts, so total wall time can exceed five seconds.
    A failed switch cannot guarantee the old handle is still usable; best-effort
    stop is attempted and failure is returned, never reported as a successful read.
"""
    devices = _devices()
    if not devices:
        return
    if len(devices) != 1:
        raise RuntimeError('Exactly one Sony camera must be connected')
    device = devices[0]
    if isinstance(device, SonyMscExtCmdDevice):
        if not isinstance(device.driver, GenericUsbDriver):
            raise RuntimeError('MSC service transition requires libusb')
        auth = SonySenserAuthDevice(device.driver)
        try:
            auth.start()
            auth.authenticate()
            device = None
            for _ in range(10):
                time.sleep(0.5)
                try:
                    candidates = _devices()
                except Exception:
                    continue
                if len(candidates) > 1:
                    raise RuntimeError('More than one Sony camera detected')
                if len(candidates) == 1 and isinstance(candidates[0], SonySenserDevice):
                    device = candidates[0]
                    break
            if device is None:
                raise RuntimeError('Service-mode re-enumeration timed out')
        except Exception:
            try:
                auth.stop()
            except Exception:
                pass
            raise
    if not isinstance(device, SonySenserDevice):
        raise RuntimeError('Unsupported USB mode')
    return (_service or _read_service)(device, callback)


def _context_service(device, callback):
    if not isinstance(device.driver, GenericUsbDriver):
        raise RuntimeError('Senser requires libusb transport')
    auth = SonySenserAuthDevice(device.driver)
    primary = None
    try:
        auth.start()
        auth.authenticate()
        camera = SonySenserCamera(device)
        backend = SenserPlatformBackend(camera)
        backend.start()
        return callback(camera, backend, PropertyInterface(backend))
    except BaseException as exc:
        primary = exc
        raise
    finally:
        _stop_service(auth, primary)


def run_session(callback):
    """Installer-only context; caller enforces identity before opening terminal.

    This is not exposed as a browser endpoint. The public identity reader keeps
    its separate fixed read callback and never enables terminal or file writes.
    """
    return read_identity(callback, _service=_context_service)
