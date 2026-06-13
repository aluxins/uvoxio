import uasyncio as asyncio
from machine import Pin, SPI
import time


class MFRC522:

    OK = 0
    NOTAGERR = 1
    ERR = 2

    REQIDL = 0x26

    def __init__(self, spi: SPI, cs: Pin, rst: Pin = None):

        self.spi = spi
        self.cs = cs
        self.rst = rst

        self.cs.init(Pin.OUT, value=1)

        if rst is not None:
            self.rst.init(Pin.OUT, value=1)

        self._running = False

        self._last_uid = None
        self._last_seen = 0

        self.init()

    # ---------------- LOW LEVEL ----------------

    def _wreg(self, reg, val):
        self.cs(0)
        self.spi.write(bytearray([(reg << 1) & 0x7E, val]))
        self.cs(1)

    def _rreg(self, reg):
        self.cs(0)
        self.spi.write(bytearray([((reg << 1) & 0x7E) | 0x80]))
        val = self.spi.read(1)[0]
        self.cs(1)
        return val

    def _set_bitmask(self, reg, mask):
        self._wreg(reg, self._rreg(reg) | mask)

    def _clear_bitmask(self, reg, mask):
        self._wreg(reg, self._rreg(reg) & (~mask))

    def _hardware_reset(self):
        self.rst(0)
        time.sleep_ms(50)
        self.rst(1)
        time.sleep_ms(50)

    def _software_reset(self):
        self._wreg(0x01, 0x0F)
        time.sleep_ms(50)

    def reset(self):
        if self.rst is not None:
            self._hardware_reset()
        else:
            self._software_reset()

    def init(self):
        self.reset()

        self._wreg(0x2A, 0x8D)
        self._wreg(0x2B, 0x3E)
        self._wreg(0x2D, 30)
        self._wreg(0x2C, 0)

        self._wreg(0x15, 0x40)
        self._wreg(0x11, 0x3D)

        self.antenna_on()

    def antenna_on(self):
        if ~(self._rreg(0x14) & 0x03):
            self._set_bitmask(0x14, 0x03)

    # ---------------- CARD OPS ----------------

    async def request(self, mode):

        self._wreg(0x0D, 0x07)

        stat, recv, bits = await self._tocard(
            0x0C,
            [mode]
        )

        if stat != self.OK or bits != 0x10:
            stat = self.ERR

        return stat, bits

    async def anticoll(self):

        ser_chk = 0
        ser = [0x93, 0x20]

        self._wreg(0x0D, 0x00)

        stat, recv, bits = await self._tocard(
            0x0C,
            ser
        )

        if stat == self.OK:

            if len(recv) == 5:

                for i in range(4):
                    ser_chk ^= recv[i]

                if ser_chk != recv[4]:
                    stat = self.ERR
            else:
                stat = self.ERR

        return stat, recv

    async def _tocard(self, cmd, send):

        recv = bytearray()
        bits = 0
        stat = self.ERR

        self._wreg(0x01, 0x00)
        self._wreg(0x04, 0x7F)
        self._set_bitmask(0x0A, 0x80)

        for c in send:
            self._wreg(0x09, c)

        self._wreg(0x01, cmd)

        if cmd == 0x0C:
            self._set_bitmask(0x0D, 0x80)

        t0 = time.ticks_us()

        while True:

            irq = self._rreg(0x04)

            if irq & 0x30:
                break

            if time.ticks_diff(time.ticks_us(), t0) > 5000:
                break

            await asyncio.sleep_ms(0)

        self._clear_bitmask(0x0D, 0x80)

        if irq & 0x30:

            if (self._rreg(0x06) & 0x1B) == 0:

                stat = self.OK

                n = self._rreg(0x0A)

                last_bits = self._rreg(0x0C) & 0x07

                if last_bits:
                    bits = (n - 1) * 8 + last_bits
                else:
                    bits = n * 8

                for _ in range(n):
                    recv.append(self._rreg(0x09))

        return stat, bytes(recv), bits

    # ---------------- ASYNC ----------------

    async def read(self, string_uid=False):

        if not self._running:
            return None

        stat, _ = await self.request(self.REQIDL)

        await asyncio.sleep_ms(0)

        if stat != self.OK:
            return None

        stat, uid = await self.anticoll()

        await asyncio.sleep_ms(0)

        if stat != self.OK:
            return None

        return (
            self._uid_to_str(uid)
            if string_uid
            else uid
        )

    def _uid_to_str(self, uid):
        #return "".join("%02X" % i for i in uid)
        return uid.hex().upper()

    async def start(self):
        if not self._running:
            self._running = True

    async def stop(self):
        self._running = False