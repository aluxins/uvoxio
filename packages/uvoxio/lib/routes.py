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
        self._reading_block_size = 64

    async def __read_file(self, w, path):
        try:
            with open(path, "rb") as f:
                while True:
                    chunk = f.read(self._reading_block_size)
                    if not chunk:
                        break
                    w.write(chunk)
                    chunk = None

                    await asyncio.sleep_ms(1)

                gc.collect()
                f.close()

        except OSError:
            w.write(b'File not found: ' + path)

    # -------------------------
    # Обработчик маршрутов
    # -------------------------
    async def setup(self):

        # Index page.
        @self._client.route('/')
        async def handler(r, w):
            w.write(b'<html>\n<body>\n<pre>\nIndex page.\nGo to the '
                    b'<a href="/auth">Authentication page</a>.'
                    b'\nUptime ' +  str(self._health().get("uptime", 0)).encode() +
                    b' s.</pre>\n</body>\n</html>')
            if self._debug: print(r.method, r.headers, r.path, r.query)
            await w.drain()

        # Authentication page.
        @self._client.route('/auth', auth=True)
        async def handler(r, w):
            w.write(b'<html><body>Authentication page. Go to the '
                    b'<a href="/">Index page</a>.</body></html>')
            if self._debug: print(r.method, r.headers, r.path, r.query)
            await w.drain()
