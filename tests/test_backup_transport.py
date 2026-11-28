"""The unsupported large Backup handshake must never reach a USB endpoint."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from transport_vendor.pmca.usb.sony import SonySenserCamera


class BackupTransportTests(unittest.TestCase):
    def test_large_payload_rejected_before_any_usb_request(self):
        device=Mock();camera=SonySenserCamera(device)
        for size in (289,1280,4608):
            with self.subTest(size=size),self.assertRaisesRegex(ValueError,'288-byte'):
                camera.writeBackup(0x30001,bytes(size))
        device.sendSenserPacket.assert_not_called()

    def test_existing_single_byte_setting_packet_unchanged(self):
        device=Mock();device.sendSenserPacket.return_value=(0,b'')
        camera=SonySenserCamera(device);camera.writeBackup(0x9503,b'\x01')
        device.sendSenserPacket.assert_called_once_with(0x40,b'\x03\x06\x02\x00\x03\x95\x00\x00\x01')


if __name__=='__main__':unittest.main()
