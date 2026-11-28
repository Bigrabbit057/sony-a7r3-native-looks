"""Do not probe USB or collect installed system drivers during PyInstaller build."""
# hooks-contrib pyi_rth_usb imports all three wrappers on frozen startup.
# Pure Python wrappers do not enumerate devices or bundle system driver DLLs.
hiddenimports = ['usb.backend.libusb0', 'usb.backend.libusb1', 'usb.backend.openusb']
binaries = []
datas = []
