# SPDX-License-Identifier: BSD-2-Clause
#
# Copyright (c) 2026 Jonathan Roemer
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
# 1. Redistributions of source code must retain the above copyright notice,
#    this list of conditions and the following disclaimer.
# 2. Redistributions in binary form must reproduce the above copyright notice,
#    this list of conditions and the following disclaimer in the documentation
#    and/or other materials provided with the distribution.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
# ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
# LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
# CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
# SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
# CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.
"""Userspace driver for Prolific PL2303G-series USB serial cables.

Talks to the cable through libusb (via pyusb), so no kernel extension, system
extension or vendor app is needed. It offers the part of pyserial's Serial
interface that most serial tools use: write, read, in_waiting, flush, the dtr
and rts lines, and close.

    import pl2303g
    with pl2303g.PL2303G(baudrate=9600) as port:
        port.write(b"hello")
        print(port.read(5))

Run "python -m pl2303g" to find the cable and show its settings.

The request numbers follow the PL2303HXN handling in FreeBSD's uplcom(4)
driver (sys/dev/usb/serial/uplcom.c, BSD-2-Clause). No code is copied.
"""
import struct
import time

import usb.backend.libusb1
import usb.core
import usb.util

VENDOR = 0x067B
# PL2303 GC, GB, GT, GL, GE, GS
PRODUCTS = (0x23A3, 0x23B3, 0x23C3, 0x23D3, 0x23E3, 0x23F3)

VENDOR_OUT = 0x40           # host to device, vendor, device
CLASS_IFACE_OUT = 0x21      # host to device, class, interface
SET_REQUEST_HXN = 0x80
SET_LINE_CODING = 0x20
SET_CONTROL_LINE_STATE = 0x22
LINE_DTR = 0x01
LINE_RTS = 0x02
STOPBITS = {1: 0, 1.5: 1, 2: 2}
PARITY = {"N": 0, "O": 1, "E": 2, "M": 3, "S": 4}
LIBUSB_PATHS = ("/opt/homebrew/lib/libusb-1.0.dylib",
                "/usr/local/lib/libusb-1.0.dylib")


def _backend():
    backend = usb.backend.libusb1.get_backend()
    for path in LIBUSB_PATHS:
        if backend:
            break
        backend = usb.backend.libusb1.get_backend(find_library=lambda _: path)
    if not backend:
        raise OSError("libusb was not found")
    return backend


class PL2303G:
    def __init__(self, baudrate=9600, bytesize=8, parity="N", stopbits=1,
                 timeout=0.25, dtr=True, rts=True, device=None):
        self.baudrate = baudrate
        self.timeout = timeout
        self._buffer = bytearray()
        self._dev = device or usb.core.find(
            backend=_backend(),
            custom_match=lambda d: d.idVendor == VENDOR
            and d.idProduct in PRODUCTS)
        if self._dev is None:
            raise OSError("no PL2303G cable found")
        try:
            self._dev.get_active_configuration()
        except usb.core.USBError:
            self._dev.set_configuration()
        intf = self._dev.get_active_configuration()[(0, 0)]
        self._iface = intf.bInterfaceNumber
        usb.util.claim_interface(self._dev, self._iface)

        def endpoint(direction):
            return usb.util.find_descriptor(
                intf, custom_match=lambda e:
                usb.util.endpoint_type(e.bmAttributes)
                == usb.util.ENDPOINT_TYPE_BULK
                and usb.util.endpoint_direction(e.bEndpointAddress)
                == direction)

        self._in = endpoint(usb.util.ENDPOINT_IN)
        self._out = endpoint(usb.util.ENDPOINT_OUT)
        if self._in is None or self._out is None:
            raise OSError("cable has no bulk data endpoints")

        # reset both data pipes
        self._vendor(0x07, 0x03)
        self._dev.ctrl_transfer(CLASS_IFACE_OUT, SET_LINE_CODING, 0,
                                self._iface,
                                struct.pack("<IBBB", baudrate,
                                            STOPBITS[stopbits],
                                            PARITY[parity], bytesize))
        # hardware flow control off
        self._vendor(0x0A, 0xFF)
        self._dtr, self._rts = bool(dtr), bool(rts)
        self._set_lines()
        time.sleep(0.1)
        self._fill(50)
        self._buffer.clear()

    def _set_lines(self):
        line = (LINE_DTR if self._dtr else 0) | (LINE_RTS if self._rts else 0)
        self._dev.ctrl_transfer(CLASS_IFACE_OUT, SET_CONTROL_LINE_STATE,
                                line, self._iface)

    @property
    def dtr(self):
        return self._dtr

    @dtr.setter
    def dtr(self, on):
        self._dtr = bool(on)
        self._set_lines()

    @property
    def rts(self):
        return self._rts

    @rts.setter
    def rts(self, on):
        self._rts = bool(on)
        self._set_lines()

    def _vendor(self, value, index):
        self._dev.ctrl_transfer(VENDOR_OUT, SET_REQUEST_HXN, value, index)

    def _fill(self, timeout_ms):
        try:
            data = self._in.read(self._in.wMaxPacketSize * 8, timeout_ms)
        except usb.core.USBTimeoutError:
            return
        self._buffer.extend(data)

    def write(self, data):
        data = bytes(data)
        sent = 0
        while sent < len(data):
            sent += self._out.write(data[sent:], 2000)
        return sent

    def flush(self):
        pass

    def inWaiting(self):
        self._fill(5)
        return len(self._buffer)

    in_waiting = property(inWaiting)

    def read(self, size=1):
        deadline = time.time() + (self.timeout or 0)
        while len(self._buffer) < size and time.time() < deadline:
            self._fill(20)
        data = bytes(self._buffer[:size])
        del self._buffer[:size]
        return data

    def reset_input_buffer(self):
        self._fill(5)
        self._buffer.clear()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        if self._dev is not None:
            usb.util.release_interface(self._dev, self._iface)
            usb.util.dispose_resources(self._dev)
            self._dev = None


def main():
    port = PL2303G()
    dev = port._dev
    coding = bytes(dev.ctrl_transfer(0xA1, 0x21, 0, port._iface, 7))
    baud, stop, parity, bits = struct.unpack("<IBBB", coding)
    print("Found PL2303G cable %04x:%04x" % (dev.idVendor, dev.idProduct))
    print("Bulk in 0x%02x, bulk out 0x%02x, %d-byte packets"
          % (port._in.bEndpointAddress, port._out.bEndpointAddress,
             port._in.wMaxPacketSize))
    print("Chip reports %d baud, %d%s%s"
          % (baud, bits, "NOEMS"[parity], (1, 1.5, 2)[stop]))
    port.close()
    print("Opened and closed with no system driver.")


if __name__ == "__main__":
    main()
