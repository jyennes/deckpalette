"""Watches the Steam Deck's back buttons. Read-only: nothing is sent to the
controller, and Steam and the game still see every press."""
import asyncio
import glob
import os

import decky

SYS_HIDRAW = "/sys/class/hidraw"
DEV = "/dev"
DECK_ID = "000028DE:00001205"
GAMEPAD_INTERFACE = ":1.2/"  # the other two are keyboard and mouse emulation
STATE_REPORT = 0x09
REPORT_SIZE = 64
# (byte, bit) in the report, from the Linux hid-steam driver.
BACK_BUTTONS = {"L4": (13, 1), "R4": (13, 2), "L5": (9, 7), "R5": (10, 0)}
# About 12 reports arrive per check; the kernel keeps 64, so none are missed.
CHECK_SECONDS = 0.05
RETRY_SECONDS = 2


def find_deck():
    for entry in sorted(glob.glob(os.path.join(SYS_HIDRAW, "hidraw*"))):
        try:
            with open(os.path.join(entry, "device", "uevent")) as f:
                if DECK_ID not in f.read().upper():
                    continue
        except OSError:
            continue
        if GAMEPAD_INTERFACE in os.path.realpath(entry) + "/":
            return os.path.join(DEV, os.path.basename(entry))
    return None


def held(report: bytes):
    if len(report) < 16 or report[2] != STATE_REPORT:
        return None
    return {name for name, (byte, bit) in BACK_BUTTONS.items() if report[byte] >> bit & 1}


class BackButtons:
    def __init__(self, on_press):
        self.on_press = on_press
        self.connected = False

    async def run(self):
        """Runs until cancelled, reconnecting after sleep or errors."""
        while True:
            fd = None
            try:
                path = find_deck()
                if path is None:
                    raise OSError("Steam Deck controls not found")
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
                self.connected = True
                await self.read(fd)
            except OSError as e:
                if self.connected:
                    decky.logger.warning(f"back buttons: {e}")
            finally:
                self.connected = False
                if fd is not None:
                    os.close(fd)
            await asyncio.sleep(RETRY_SECONDS)

    async def read(self, fd: int):
        before = None  # a button already held when we start is not a press
        while True:
            while True:
                try:
                    report = os.read(fd, REPORT_SIZE)
                except BlockingIOError:
                    break
                if not report:
                    raise OSError("controller disconnected")
                now = held(report)
                if now is None:
                    continue
                if before is not None:
                    for name in sorted(now - before):
                        self.on_press(name)
                before = now
            await asyncio.sleep(CHECK_SECONDS)
