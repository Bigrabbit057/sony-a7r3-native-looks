"""Do not probe USB or collect installed system drivers during PyInstaller build."""
hiddenimports = ['usb.backend.libusb0']
binaries = []
datas = []
