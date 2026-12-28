# SPDX-License-Identifier: BSD-2-Clause
"""Tests against a fake USB device, so no cable is needed."""
import struct
import unittest

import usb.core
import usb.util

import pl2303g


class Endpoint:
    wMaxPacketSize = 64
    bmAttributes = usb.util.ENDPOINT_TYPE_BULK

    def __init__(self, dev, address):
        self.dev = dev
        self.bEndpointAddress = address

    def read(self, size, timeout):
        if not self.dev.rx:
            raise usb.core.USBTimeoutError("timeout")
        data, self.dev.rx = self.dev.rx[:size], self.dev.rx[size:]
        return data

    def write(self, data, timeout):
        # accept 5 bytes at a time, and echo like a one-wire radio cable
        self.dev.tx += data[:5]
        self.dev.rx += data[:5]
        return len(data[:5])


class Interface(list):
    bInterfaceNumber = 0


class Device:
    idVendor, idProduct = 0x067B, 0x23A3

    def __init__(self):
        self.rx = b""
        self.tx = b""
        self.control = []
        self.intf = Interface([Endpoint(self, 0x02), Endpoint(self, 0x83)])

    def get_active_configuration(self):
        return {(0, 0): self.intf}

    def ctrl_transfer(self, *args):
        self.control.append(args)


class PL2303GTest(unittest.TestCase):
    def setUp(self):
        self._claim = usb.util.claim_interface
        self._release = usb.util.release_interface
        self._dispose = usb.util.dispose_resources
        usb.util.claim_interface = lambda dev, iface: None
        usb.util.release_interface = lambda dev, iface: None
        usb.util.dispose_resources = lambda dev: None
        self.dev = Device()

    def tearDown(self):
        usb.util.claim_interface = self._claim
        usb.util.release_interface = self._release
        usb.util.dispose_resources = self._dispose

    def test_setup_requests(self):
        pl2303g.PL2303G(baudrate=9600, device=self.dev)
        self.assertEqual(self.dev.control, [
            (0x40, 0x80, 0x07, 0x03),
            (0x21, 0x20, 0, 0, struct.pack("<IBBB", 9600, 0, 0, 8)),
            (0x40, 0x80, 0x0A, 0xFF),
            (0x21, 0x22, 0x03, 0),
        ])

    def test_line_settings(self):
        pl2303g.PL2303G(baudrate=115200, bytesize=7, parity="E", stopbits=2,
                        device=self.dev)
        self.assertEqual(self.dev.control[1][4],
                         struct.pack("<IBBB", 115200, 2, 2, 7))

    def test_dtr_rts(self):
        port = pl2303g.PL2303G(dtr=False, rts=True, device=self.dev)
        self.assertEqual(self.dev.control[-1], (0x21, 0x22, 0x02, 0))
        port.dtr = True
        self.assertEqual(self.dev.control[-1], (0x21, 0x22, 0x03, 0))
        port.rts = False
        self.assertEqual(self.dev.control[-1], (0x21, 0x22, 0x01, 0))

    def test_write_and_read(self):
        port = pl2303g.PL2303G(device=self.dev)
        self.assertEqual(port.write(b"PROGRAM-1234567"), 15)
        self.assertEqual(self.dev.tx, b"PROGRAM-1234567")
        self.assertEqual(port.in_waiting, 15)
        self.assertEqual(port.read(), b"P")
        self.assertEqual(port.read(6), b"ROGRAM")
        self.assertEqual(port.inWaiting(), 8)
        self.assertEqual(port.read(100), b"-1234567")
        self.assertEqual(port.read(), b"")

    def test_stale_input_dropped_on_open(self):
        self.dev.rx = b"stale"
        port = pl2303g.PL2303G(device=self.dev)
        self.assertEqual(port.in_waiting, 0)

    def test_context_manager_closes(self):
        with pl2303g.PL2303G(device=self.dev) as port:
            pass
        self.assertIsNone(port._dev)
        port.close()


if __name__ == "__main__":
    unittest.main()
