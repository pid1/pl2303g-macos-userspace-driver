# AGENTS.md

One file, `pl2303g.py`: a userspace driver for Prolific PL2303G USB serial cables, on pyusb and
libusb. BSD 2-Clause.

- Tests: `python -m unittest discover -s tests`. They use a fake USB device and need no cable.
- With a cable plugged in, `python -m pl2303g` opens it and prints its settings.
- The README's "What it has been tested with" lists only what was run on real hardware. Keep it
  that way: add a chip, setting or system there only after trying it.
- Never copy code from the Linux kernel's `pl2303.c` (GPL) or from CHIRP (GPL). FreeBSD's
  `uplcom.c` is the BSD reference for request numbers.
- `marketing/features.json` feeds the landing page at pl2303g-macos-userspace-driver.pid1.space,
  built in `pid1/pid1.github.io`. A feature change updates it in the same commit.
