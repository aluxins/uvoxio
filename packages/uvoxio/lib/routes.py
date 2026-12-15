import gc
import uasyncio as asyncio


class Routes:

    MIME_TYPES = {
        ".html": "text/html",
        ".css": "text/css",
        ".js": "application/javascript",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".ico": "image/x-icon",
        ".svg": "image/svg+xml",
        ".webp": "image/webp",
    }

    def __init__(self, client, config, settings, params, bus, health, path_html="", debug=False):
        self._client = client
        self._config = config
        self._settings = settings
        self._params = params
        self._bus = bus
        self._health = health
        self._path_html = path_html
        self._debug = debug

        # Reading a file in blocks.
        self._reading_block_size = 256

    def _get_params(self, name=None, default=None):

        if name:
            return self._params.get(name, default)
        return self._params.all()

    async def _read_file(self, w, path):

        try:
            with open(path, "rb") as f:
                while True:
                    chunk = f.read(self._reading_block_size)
                    if not chunk:
                        break
                    w.write(chunk)
                    chunk = None

                    await w.drain()
                    await asyncio.sleep_ms(1)

        except OSError:
            w.write(b'File not found: ' + path)

        finally:
            if f is not None:
                f.close()
                gc.collect()

    async def _web_page(self, r, w, body):
        """
        Конструктор web-страницы.
        """

        try:
            content_type = self.MIME_TYPES.get(".html")
            w.write(b'HTTP/1.1 200 OK\r\n')
            w.write(b'Connection: close\r\n')
            w.write(b'Content-Type: ' + content_type.encode() + b'; charset=utf-8\r\n')
            w.write(b'Cache-Control: no-cache, no-store\r\n')
            w.write(b'\r\n')
            w.write(b'<html>\n<body>\n<pre>\n')
            w.write(body.encode())
            w.write(b'\n</pre>\n</body>\n</html>')
            await w.drain()
            return True
        except Exception as e:
            if self._debug: print(f"Ошибка конструктора web-страницы: {e}")
            return False

    # -------------------------
    # Обработчик маршрутов
    # -------------------------
    async def setup(self):

        # Index page.
        @self._client.route('/')
        async def handler(r, w):
            await self._web_page(r, w, (f'Uptime {str(self._health().get("uptime", 0))}.\n' +
                                     'Go to the <a href="/auth">Authentication page.</a>'))
            if self._debug: print(r.method, r.headers, r.path, r.query)


        # Authentication page.
        @self._client.route('/auth', auth=True)
        async def handler(r, w):
            await self._web_page(r, w, f'Authentication page.\nGo to the <a href="/">Index page</a>')
