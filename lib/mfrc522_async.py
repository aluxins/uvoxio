import uasyncio as asyncio
from machine import Pin, SPI
import time
from core.queue import Queue


class MFRC522:

    OK = 0
    NOTAGERR = 1
    ERR = 2

    REQIDL = 0x26

    def __init__(self, spi: SPI, cs: Pin, rst: Pin):

        self.spi = spi
        self.cs = cs
        self.rst = rst

        self.cs.init(Pin.OUT, value=1)
        self.rst.init(Pin.OUT, value=1)

        self._queue = Queue(5)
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

    def reset(self):
        self.rst(0)
        time.sleep_ms(50)
        self.rst(1)
        time.sleep_ms(50)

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

    def request(self, mode):
        self._wreg(0x0D, 0x07)
        stat, recv, bits = self._tocard(0x0C, [mode])

        if stat != self.OK or bits != 0x10:
            stat = self.ERR

        return stat, bits

    def anticoll(self):
        ser_chk = 0
        ser = [0x93, 0x20]

        self._wreg(0x0D, 0x00)
        stat, recv, bits = self._tocard(0x0C, ser)

        if stat == self.OK:
            if len(recv) == 5:
                for i in range(4):
                    ser_chk ^= recv[i]
                if ser_chk != recv[4]:
                    stat = self.ERR
            else:
                stat = self.ERR

        return stat, recv

    def _tocard(self, cmd, send):

        recv = []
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

        # Неблокирующее ожидание (ограниченный цикл)
        for i in range(200):

            n = self._rreg(0x04)

            if n & 0x30:
                break

            if i % 20 == 0:
                time.sleep_us(50)  # маленькая пауза CPU

        self._clear_bitmask(0x0D, 0x80)

        if i != 0:
            if (self._rreg(0x06) & 0x1B) == 0x00:

                stat = self.OK

                n = self._rreg(0x0A)
                last_bits = self._rreg(0x0C) & 0x07

                if last_bits:
                    bits = (n - 1) * 8 + last_bits
                else:
                    bits = n * 8

                for _ in range(n):
                    recv.append(self._rreg(0x09))

            else:
                stat = self.ERR

        return stat, recv, bits

    # ---------------- ASYNC ----------------

    async def read(self, interval_ms=500):

        while self._running:

            stat, _ = self.request(self.REQIDL)

            if stat == self.OK:

                stat, uid = self.anticoll()

                if stat == self.OK:

                    uid_tuple = tuple(uid)
                    '''now = time.ticks_ms()

                    # анти-дребезг + защита от спама
                    if (
                        uid_tuple != self._last_uid or
                        time.ticks_diff(now, self._last_seen) > 2000
                    ):
                        self._last_uid = uid_tuple
                        self._last_seen = now

                        try:
                            await self._queue.put(self._uid_to_str(uid_tuple))
                        except:
                            pass'''

                    return self._uid_to_str(uid_tuple)

            else:
                self._last_uid = None

            await asyncio.sleep_ms(interval_ms)

    def _uid_to_str(self, uid):
        return "".join("%02X" % i for i in uid)

    async def start(self, interval_ms=500):
        if not self._running:
            self._running = True
            #asyncio.create_task(self._poll_task(interval_ms))

    async def stop(self):
        self._running = False

    async def wait_event(self):
        return await self._queue.get()