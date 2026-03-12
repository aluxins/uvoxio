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
        self.buffer = b''
        self.stream_raw = {}
        self._stream_status = False
        self.rx_buffer = bytearray()

    # -------------------------
    # LOW LEVEL
    # -------------------------
    def _build_cmd(self, cmd, payload=b''):
        body = struct.pack('<H', cmd) + payload
        length = struct.pack('<H', len(body))
        return self.FRAME_HEADER + length + body + self.FRAME_TAIL

    async def _read_exact(self, n):
        data = b''
        while len(data) < n:
            await asyncio.sleep(0)
            chunk = self.uart.read(n - len(data))
            if chunk:
                data += chunk
        return data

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

    async def set_distance(self, distance, stream=False):
        if 7 <= distance <= 100:
            if stream:
                self.set_stream_status(False)  # Остановка потока для сохранения параметров.
                await asyncio.sleep_ms(500)
            await self.enter_config()
            await self.write_param(self.PARAM_MAX_DISTANCE, distance)
            await self.save_params()
            current = await self.read_param(self.PARAM_MAX_DISTANCE)
            await self.exit_config()
            if stream:
                await asyncio.sleep_ms(500)
                self.set_stream_status(True)
            return current
        else:
            raise ValueError("Invalid distance")

    # -------------------------
    # DATA STREAM (ASYNC)
    # -------------------------
    async def _reader(self, callback):
        while True:
            if self._stream_status and self.uart.any():
                chunk = self.uart.read()
                if chunk:
                    self.buffer += chunk

                    while b'\n' in self.buffer:
                        line, self.buffer = self.buffer.split(b'\n', 1)

                        try:
                            line = line.decode().strip()
                            data = self._parse_data(line)
                            if data:
                                self.stream_raw = data
                                callback(self.stream_raw)

                        except Exception as e:
                            print("Parse error:", e)

            await asyncio.sleep(0)  # важно!

    def _parse_data(self, line):
        parts = line.split(":")
        if len(parts) != 2:
            return None

        key = parts[0].lower().strip()
        val = parts[1].strip()

        if key == "distance":
            return {"distance_cm": int(val)}

        return None
    
    def set_stream_status(self, activation: bool = True):
        self._stream_status = activation

    def stream(self, callback):
        self.set_stream_status(True)
        asyncio.create_task(self._reader(callback))
