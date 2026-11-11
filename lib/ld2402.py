import uasyncio as asyncio
from machine import UART
import struct


class LD2402:
    FRAME_HEADER = b'\xFD\xFC\xFB\xFA'
    FRAME_TAIL   = b'\x04\x03\x02\x01'

    DATA_HEADER = b'\xF4\xF3\xF2\xF1'
    DATA_TAIL   = b'\xF8\xF7\xF6\xF5'
    
    # Parameters                        Description                                     Parameter range
    PARAM_MAX_DISTANCE       = 0x0001 # Max detection distance.                         7-100 (maximum setting range is 10m).
    PARAM_TIMEOUT            = 0x0004 # Target disappearance delay.                     0-65535 seconds.
    PARAM_POWER_INTERFERENCE = 0x0005 # Power supply interference alarm (read-only).    0: not performed; 1: no interference; 2: There is interference.
    PARAM_TRIGGER_THRESHOLD  = 0x0010 # Motion trigger threshold base (0x0010-0x001F)   0-95 , is the square of the modulus value
    PARAM_MICRO_THRESHOLD    = 0x0030 # Micromotion threshold base (0x0030-0x003F)      0-95 , is the square of the modulus value
    PARAM_AGC                = 0x00EE # Automatic gain control.
    
    def __init__(self, uart: UART):
        self.uart = uart
        self.data = {"distance" : 0}
        self._stream_status = False
        self.rx_buffer = bytearray(256)
        self.version = None
        self.serial = None
        self.distance = None

    # -------------------------
    # LOW LEVEL
    # -------------------------
    def _build_cmd(self, cmd, payload=b''):
        body = struct.pack('<H', cmd) + payload
        length = struct.pack('<H', len(body))
        return self.FRAME_HEADER + length + body + self.FRAME_TAIL

    async def _read_exact(self, n):

        buf = bytearray(n)
        pos = 0

        while pos < n:

            chunk = self.uart.read(n - pos)

            if chunk:
                ln = len(chunk)
                buf[pos:pos + ln] = chunk
                pos += ln
            else:
                await asyncio.sleep_ms(0)

        return buf

    async def _read_frame(self):
        # ищем заголовок
        while True:
            b = self.uart.read(1)
            if not b:
                await asyncio.sleep(0)
                continue

            self.rx_buffer += b

            if self.rx_buffer.endswith(self.FRAME_HEADER):
                break

        length = await self._read_exact(2)
        length = struct.unpack('<H', length)[0]

        payload = await self._read_exact(length)
        tail = await self._read_exact(4)

        if tail != self.FRAME_TAIL:
            raise ValueError("Invalid frame tail")

        return payload

    async def send_cmd(self, cmd, payload=b''):
        frame = self._build_cmd(cmd, payload)
        self.uart.write(frame)
        await asyncio.sleep(0.2)
        return await self._read_frame()

    # -------------------------
    # COMMAND MODE
    # -------------------------
    async def enter_config(self):
        payload = struct.pack('<H', 0x0001)
        return await self.send_cmd(0x00FF, payload)

    async def exit_config(self):
        return await self.send_cmd(0x00FE)

    async def get_version(self):
        resp = await self.send_cmd(0x0000)
        status = struct.unpack('<H', resp[2:4])[0]

        if status != 0:
            raise Exception("Error")
        try:
            length = struct.unpack('<H', resp[4:6])[0]
            version = resp[6:6+length].decode()
        except Exception as e:
            raise Exception("Error")
        return version

    async def get_serial(self):
        resp = await self.send_cmd(0x0011)
        length = struct.unpack('<H', resp[4:6])[0]
        return resp[6:6+length].decode()

    async def set_output_mode(self, mode="normal"):
        if mode == "engineering":
            value = 4
        else:
            value = 100

        payload = struct.pack('<HI', 0x0000, value)
        return await self.send_cmd(0x0012, payload)

    async def read_param(self, param_id):
        payload = struct.pack('<H', param_id)
        resp = await self.send_cmd(0x0008, payload)

        if len(resp) < 8:
            raise RuntimeError("Invalid response: {}".format(resp))
        value = struct.unpack('<I', resp[4:8])[0]
        return value

    async def write_param(self, param_id, value):
        payload = struct.pack('<HI', param_id, value)
        return await self.send_cmd(0x0007, payload)
    
    async def save_params(self):
        return await self.send_cmd(0x00FD)

    async def set_agc(self):
        return await self.send_cmd(self.PARAM_AGC)

    async def set_distance(self, distance):
        if 7 <= distance <= 100:
            stream_start = False
            if self._stream_status:
                self.set_stream_status(False)  # Остановка потока для сохранения параметров.
                stream_start = True
                await asyncio.sleep_ms(500)
            await self.enter_config()
            await self.write_param(self.PARAM_MAX_DISTANCE, distance)
            await self.save_params()
            current = await self.read_param(self.PARAM_MAX_DISTANCE)
            await self.exit_config()
            if stream_start:
                await asyncio.sleep_ms(500)
                self.set_stream_status(True)
            return current
        else:
            raise ValueError("Invalid distance")

    # -------------------------
    # DATA STREAM (ASYNC)
    # -------------------------
    async def read(self, interval_ms=100):

        while True:

            if not self._stream_status:
                await asyncio.sleep_ms(50)
                continue

            n = self.uart.readinto(self.rx_buffer)

            if n:
                try:
                    line = self.rx_buffer[:n].decode().strip()
                    data = self._parse_data(line)
                    if data:
                        return data
                except Exception:
                    pass

            await asyncio.sleep_ms(interval_ms)

    def _parse_data(self, line):
        parts = line.split(":")
        if len(parts) != 2:
            return None

        key = parts[0].lower().strip()
        val = parts[1].strip()

        if key == "distance":
            self.data["distance"] = int(val)
            return self.data

        return None


    def set_stream_status(self, activation: bool = True):
        self._stream_status = activation

    async def init_params(self, agc=False):

        await self.reset()

        await asyncio.sleep_ms(500)

        await self.enter_config()

        await self._get_params()

        await self.set_output_mode("normal")

        await self.save_params()

        if agc:
            await self.set_agc()

        await self.exit_config()

        await self.reset()

    async def _get_params(self):

        self.version = await self.get_version()
        self.serial = await self.get_serial()
        self.distance = await self.read_param(self.PARAM_MAX_DISTANCE)

    async def clear_rx_buffer(self):
        """
        Очистка накопленного буфера uart.
        """

        while self.uart.any():
            self.uart.readinto(self.rx_buffer)

    async def reset(self):

        self.set_stream_status(False)
        await self.clear_rx_buffer()
