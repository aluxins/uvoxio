from machine import Pin
import time
import uasyncio as asyncio

class MFRC522:

    OK = 0
    NOTAGERR = 1
    ERR = 2

    REQIDL = 0x26
    REQALL = 0x52

    def __init__(self, spi, cs, rst):
        self.spi = spi
        self.cs = Pin(cs, Pin.OUT)
        self.rst = Pin(rst, Pin.OUT)

        self.cs.value(1)
        self.rst.value(1)

        self.init()

    # ---------------- SPI ----------------
    def _wreg(self, reg, val):
        self.cs.value(0)
        self.spi.write(bytearray([(reg << 1) & 0x7E, val]))
        self.cs.value(1)

    def _rreg(self, reg):
        self.cs.value(0)
        self.spi.write(bytearray([((reg << 1) & 0x7E) | 0x80]))
        val = self.spi.read(1)[0]
        self.cs.value(1)
        return val

    def _sbits(self, reg, mask):
        self._wreg(reg, self._rreg(reg) | mask)

    def _cbits(self, reg, mask):
        self._wreg(reg, self._rreg(reg) & (~mask))

    # ---------------- Init ----------------
    def reset(self):
        self._wreg(0x01, 0x0F)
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
            self._sbits(0x14, 0x03)

    # ---------------- Core ----------------
    def _tocard(self, cmd, send):
        recv = []
        bits = 0
        stat = self.ERR

        irq_en = 0x00
        wait_irq = 0x00

        if cmd == 0x0E:
            irq_en = 0x12
            wait_irq = 0x10
        elif cmd == 0x0C:
            irq_en = 0x77
            wait_irq = 0x30

        self._wreg(0x02, irq_en | 0x80)
        self._cbits(0x04, 0x80)
        self._sbits(0x0A, 0x80)
        self._wreg(0x01, 0x00)

        for c in send:
            self._wreg(0x09, c)

        self._wreg(0x01, cmd)

        if cmd == 0x0C:
            self._sbits(0x0D, 0x80)

        i = 2000
        while True:
            n = self._rreg(0x04)
            i -= 1
            if not ((i != 0) and not (n & 0x01) and not (n & wait_irq)):
                break

        self._cbits(0x0D, 0x80)

        if i != 0:
            if (self._rreg(0x06) & 0x1B) == 0x00:
                stat = self.OK

                if n & irq_en & 0x01:
                    stat = self.NOTAGERR

                if cmd == 0x0C:
                    n = self._rreg(0x0A)
                    last_bits = self._rreg(0x0C) & 0x07

                    if last_bits != 0:
                        bits = (n - 1) * 8 + last_bits
                    else:
                        bits = n * 8

                    for _ in range(n):
                        recv.append(self._rreg(0x09))
            else:
                stat = self.ERR

        return stat, recv, bits

    # ---------------- High-level ----------------
    def request(self, mode):
        self._wreg(0x0D, 0x07)
        stat, recv, bits = self._tocard(0x0C, [mode])

        if (stat != self.OK) or (bits != 0x10):
            stat = self.ERR

        return stat, bits

    def anticoll(self):
        ser = [0x93, 0x20]
        self._wreg(0x0D, 0x00)

        stat, recv, bits = self._tocard(0x0C, ser)

        if stat == self.OK and len(recv) == 5:
            check = 0
            for i in range(4):
                check ^= recv[i]

            if check != recv[4]:
                stat = self.ERR
        else:
            stat = self.ERR

        return stat, recv

    # ---------------- Ultralight / NTAG ----------------
    def read_block(self, block):
        cmd = [0x30, block]
        cmd += self._crc(cmd)

        stat, data, _ = self._tocard(0x0C, cmd)

        if stat == self.OK:
            return data
        return None

    def read_tag_memory(self, start=4, blocks=16):
        data = []

        for i in range(start, start + blocks):
            block = self.read_block(i)
            if block:
                data.extend(block)
            else:
                break

        return data

    # ---------------- NDEF ----------------
    def find_ndef(self, data):
        i = 0
        while i < len(data):
            if data[i] == 0x03:
                length = data[i + 1]
                return data[i + 2:i + 2 + length]
            i += 1
        return None

    def parse_ndef(self, ndef):
        if not ndef:
            return None

        header = ndef[0]
        type_length = ndef[1]
        payload_length = ndef[2]

        type_field = ndef[3:3 + type_length]
        payload = ndef[3 + type_length:3 + type_length + payload_length]

        # URI
        if type_field == b'U':
            prefix_map = [
                "", "http://www.", "https://www.",
                "http://", "https://"
            ]
            prefix = prefix_map[payload[0]]
            return prefix + payload[1:].decode()

        # TEXT
        if type_field == b'T':
            lang_len = payload[0] & 0x3F
            return payload[1 + lang_len:].decode()

        return payload

    # ---------------- CRC ----------------
    def _crc(self, data):
        self._cbits(0x05, 0x04)
        self._sbits(0x0A, 0x80)

        for c in data:
            self._wreg(0x09, c)

        self._wreg(0x01, 0x03)

        i = 0xFF
        while True:
            n = self._rreg(0x05)
            i -= 1
            if not ((i != 0) and not (n & 0x04)):
                break

        return [self._rreg(0x22), self._rreg(0x21)]

    # -------------------------
    # DATA STREAM (ASYNC)
    # -------------------------
    async def _reader(self, callback):
        while True:
            try:
                stat, _ = self.request(self.REQIDL)

                if stat == self.OK:
                    stat, uid = self.anticoll()

                    if stat == self.OK:
                        callback(self._uidToString(uid))

                        data = self.read_tag_memory()
                        ndef = self.find_ndef(data)

                        if ndef:
                            parsed = self.parse_ndef(ndef)
                            print("NDEF:", parsed)
                            print("NDEF:", self._uidToString(parsed))
                else:
                    callback('')
            except Exception as e:
                print("Parse error:", e)

            await asyncio.sleep(0)

    def _uidToString(self, uid):
        mystring = ""
        for i in uid:
            mystring = "%02X" % i + mystring
        return mystring

    def stream(self, callback):
        asyncio.create_task(self._reader(callback))