import uasyncio as asyncio
from hashlib import sha1
from binascii import b2a_base64
import struct

def unquote_plus(s):
    out = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        i += 1
        if c == '+':
            out.append(' ')
        elif c == '%':
            out.append(chr(int(s[i:i + 2], 16)))
            i += 2
        else:
            out.append(c)
    return ''.join(out)

def parse_qs(s):
    result = {}

    for x in s.split('&'):
        if not x:
            continue

        kv = x.split('=', 1)

        key = unquote_plus(kv[0])
        val = unquote_plus(kv[1]) if len(kv) > 1 else True

        parts = key.replace(']', '').split('[')

        d = result

        for part in parts[:-1]:
            if part not in d:
                d[part] = {}
            d = d[part]

        key = parts[-1]

        if key not in d:
            d[key] = val
        else:
            tmp = d[key]

            if isinstance(tmp, list):
                tmp.append(val)
            else:
                d[key] = [tmp, val]

    return result

async def _parse_request(r, w):
    line = await r.readline()
    if not line:
        raise ValueError
    parts = line.decode().split()
    if len(parts) < 3:
        raise ValueError
    r.method = parts[0]
    r.path = parts[1]
    parts = r.path.split('?', 1)
    if len(parts) < 2:
        r.query = None
    else:
        r.path = parts[0]
        r.query = parts[1]
    r.headers = await _parse_headers(r)

async def _parse_headers(r):
    headers = {}
    while True:
        line = await r.readline()
        if not line:
            break
        line = line.decode()
        if line == '\r\n':
            break
        key, value = line.split(':', 1)
        headers[key.lower()] = value.strip()
    return headers


class App:

    MAX_CLIENTS = 5

    def __init__(self, host='0.0.0.0', port=80, auth=None):
        self.host = host
        self.port = port
        self._auth = auth

        self.handlers = []

        self.server = None

        self._clients = 0
        self._next_id = 0

        # the only active SSE
        self._sse = None

    def route(self, path, methods=None, auth=False):
        if methods is None:
            methods = ['GET']

        def wrapper(handler):
            self.handlers.append((path, methods, auth, handler))
            return handler
        return wrapper

    async def _dispatch(self, r, w):

        if self._clients >= self.MAX_CLIENTS:

            try:
                self._send_503(w)
                await w.drain()
            except:
                pass

            try:
                w.close()
                await w.wait_closed()
            except:
                pass

            return

        self._clients += 1

        try:

            await _parse_request(r, w)

            for path, methods, auth, handler in self.handlers:

                if r.path != path:
                    continue

                if r.method not in methods:
                    continue

                if auth and not await self._authorization(r, w):
                    return

                await handler(r, w)
                return

            self._send_404(w)
            await w.drain()

        except Exception as e:

            print("HTTP:", e)

        finally:

            self._clients -= 1

            try:
                w.close()
                await w.wait_closed()
            except:
                pass

    def _send_401(self, w):
        w.write(
            b"HTTP/1.1 401 Unauthorized\r\n"
            b'WWW-Authenticate: Basic realm="Restricted Access"\r\n\r\n'
            b"401 Authorization Required"
        )

    def _send_403(self, w):
        w.write(
            b"HTTP/1.1 403 Forbidden\r\n\r\n"
            b"403 Forbidden"
        )

    def _send_404(self, w):
        w.write(
            b"HTTP/1.1 404 Not Found\r\n\r\n"
            b"Not Found"
        )

    def _send_503(self, w):
        w.write(
            b"HTTP/1.1 503 Busy\r\n"
            b"Connection: close\r\n\r\n"
        )

    async def _authorization(self, r, w):
        if self._auth:
            client_id = self._auth.hash_password(r.headers['user-agent'])  # Identify the client by its User-Agent.

            if self._auth.is_blocked(client_id):
                self._send_403(w)
                return False

            if not await self._auth.check(r.headers.get("authorization"), client_id):
                self._send_401(w)
                return False

        return True

    async def serve(self):
        """Run web-server"""
        while True:

            try:

                self.server = await asyncio.start_server(
                    self._dispatch,
                    self.host,
                    self.port
                )

                while True:
                    await asyncio.sleep(60)

            except Exception as e:

                print("Web server error:", e)

                await asyncio.sleep(5)


class WebSocket:

    HANDSHAKE_KEY = b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
    
    OP_TYPES = {
        0x0: 'cont',
        0x1: 'text',
        0x2: 'bytes',
        0x8: 'close',
        0x9: 'ping',
        0xa: 'pong',
    }

    @classmethod
    async def upgrade(cls, r, w):
        key = r.headers['sec-websocket-key'].encode()
        key += WebSocket.HANDSHAKE_KEY
        x = b2a_base64(sha1(key).digest()).strip()
        w.write(b'HTTP/1.1 101 Switching Protocols\r\n')
        w.write(b'Upgrade: websocket\r\n')
        w.write(b'Connection: Upgrade\r\n')
        w.write(b'Sec-WebSocket-Accept: ' + x + b'\r\n')
        w.write(b'\r\n')
        await w.drain()
        return cls(r, w)

    def __init__(self, r, w):
        self.r = r
        self.w = w

    async def recv(self):
        r = self.r
        x = await r.read(2)
        if not x or len(x) < 2:
            return None
        out = {}
        op, n = struct.unpack('!BB', x)
        out['fin'] = bool(op & (1 << 7))
        op = op & 0x0f
        if op not in WebSocket.OP_TYPES:
            raise None
        out['type'] = WebSocket.OP_TYPES[op]
        masked = bool(n & (1 << 7))
        n = n & 0x7f
        if n == 126:
            n, = struct.unpack('!H', await r.read(2))
        elif n == 127:
            n, = struct.unpack('!Q', await r.read(8))
        if masked:
            mask = await r.read(4)
        data = await r.read(n)
        if masked:
            data = bytearray(data)
            for i in range(len(data)):
                data[i] ^= mask[i % 4]
            data = bytes(data)
        if out['type'] == 'text':
            data = data.decode()
        out['data'] = data
        return out

    async def send(self, msg):
        if isinstance(msg, str):
            await self._send_op(0x1, msg.encode())
        elif isinstance(msg, bytes):
            await self._send_op(0x2, msg)

    async def _send_op(self, opcode, payload):
        w = self.w
        w.write(bytes([0x80 | opcode]))
        n = len(payload)
        if n < 126:
            w.write(bytes([n]))
        elif n < 65536:
            w.write(struct.pack('!BH', 126, n))
        else:
            w.write(struct.pack('!BQ', 127, n))
        w.write(payload)
        await w.drain()


class EventSource:

    @classmethod
    async def upgrade(cls, r, w):
        w.write(b'HTTP/1.0 200 OK\r\n')
        w.write(b'Content-Type: text/event-stream\r\n')
        w.write(b'Cache-Control: no-cache\r\n')
        w.write(b'Connection: keep-alive\r\n')
        w.write(b'Access-Control-Allow-Origin: *\r\n')
        w.write(b'\r\n')
        await w.drain()
        return cls(r, w)

    def __init__(self, r, w):
        self.r = r
        self.w = w

    async def send(self, msg, id=None, event=None):
        w = self.w
        if id is not None:
            w.write(b"id: ")
            w.write(str(id).encode())
            w.write(b"\r\n")

        if event is not None:
            w.write(b"event: ")
            w.write(event.encode())
            w.write(b"\r\n")

        w.write(b"data: ")
        if isinstance(msg, str):
            w.write(msg.encode())
        else:
            w.write(msg)

        w.write(b"\r\n\r\n")

        await w.drain()

    async def close(self):

        try:
            self.w.close()
            await self.w.wait_closed()
        except:
            pass