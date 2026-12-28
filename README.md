# pl2303g-macos-userspace-driver

An open source driver for Prolific **PL2303G** USB serial cables on **macOS**, with no kernel
extension, no system extension and no vendor app. It is one Python file that talks to the cable
through libusb.

Use it when a PL2303G cable (PL2303GC, GB, GT, GL, GE or GS, USB ID `067b:23a3` and neighbours)
shows up in System Information as "USB-Serial Controller" but no `/dev/cu.usbserial` port appears.
The serial driver built into macOS 27.0.1 does not list `067b:23a3`, and the usual fix is
Prolific's "PL2303 Serial" app, which installs a system extension.

```
$ python -m pl2303g
Found PL2303G cable 067b:23a3
Bulk in 0x83, bulk out 0x02, 64-byte packets
Chip reports 9600 baud, 8N1
Opened and closed with no system driver.
```

## Install

```bash
brew install libusb
pip install git+https://github.com/pid1/pl2303g-macos-userspace-driver
```

It needs Python 3.9 or newer, [pyusb](https://github.com/pyusb/pyusb) (installed for you) and
libusb. Or copy `pl2303g.py` next to your own script.

## Use

`PL2303G` offers the part of pyserial's `Serial` interface that most serial code uses, so it can
stand in for a `serial.Serial` object.

```python
import pl2303g

with pl2303g.PL2303G(baudrate=9600) as port:
    port.write(b"PROGRAM")
    print(port.read(3))
```

| Member | What it does |
|---|---|
| `PL2303G(baudrate=9600, bytesize=8, parity="N", stopbits=1, timeout=0.25, dtr=True, rts=True)` | Finds the first PL2303G cable and opens it |
| `write(data)` | Sends bytes, returns how many |
| `read(size=1)` | Returns up to `size` bytes, waiting up to `timeout` seconds |
| `in_waiting`, `inWaiting()` | Bytes received and not yet read |
| `dtr`, `rts` | Read or set the two output lines |
| `reset_input_buffer()`, `flush()`, `close()` | As in pyserial |

## What it has been tested with

- A PL2303GC cable (`067b:23a3`) on macOS 27.0.1, Apple silicon, Python 3.14, libusb 1.0.30.
- 9600 baud, 8 data bits, no parity, 1 stop bit.
- Reading and writing an AnyTone AT-778UV mobile radio through CHIRP's driver: 810 blocks each
  way, and the image read back matched what was written.

`python -m unittest discover -s tests` runs the tests against a fake USB device, so they need no
cable.

## Limits

- **It is not a serial port.** Nothing appears in `/dev`, so programs that ask for a port name
  (screen, minicom, CHIRP's own window) can't use it. Your code has to import it.
- **Only the tested setup is known to work.** The other PL2303G product IDs and other line
  settings follow FreeBSD's driver but have not been tried on hardware.
- **No input lines, flow control or break.** CTS, DSR, DCD and RI are not read, hardware flow
  control is switched off, and there is no `send_break`.
- **Reads poll the cable.** That suits request and reply protocols. It is not meant for high
  speed streaming.
- **One cable.** It opens the first PL2303G it finds.
- Older PL2303 chips (HX, TA and others) use different requests and are not supported. macOS
  already has a driver for several of them.

## How it works

The chip needs four USB control requests to become a working serial port: reset the data pipes,
set the line coding, switch hardware flow control off, and set DTR and RTS. After that, bytes go
out on one bulk endpoint and come back on another. The request numbers follow the PL2303HXN
handling in FreeBSD's [uplcom(4)](https://github.com/freebsd/freebsd-src/blob/main/sys/dev/usb/serial/uplcom.c)
driver, which is BSD licensed. No code is copied from it.

## License

BSD 2-Clause, see [LICENSE](LICENSE). pyusb is BSD 3-Clause and libusb is LGPL 2.1; both are
used as separate libraries.

This is an independent project. It is not made or endorsed by Prolific Technology Inc.
