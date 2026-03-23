import utime
import lib.aioweb as web
import uasyncio as asyncio
import json
from ubinascii import a2b_base64

class Routes:

    MAX_ATTEMPTS = 5 # максимальное количество неудачных попыток авторизации.
    BLOCK_TIME = 30  # блокировка авторизации в секундах.
    PATH_HTML = 'html'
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

    def __init__(self, app, config, parameter_buffer, bus, wifi_scan_handler, health_handler):
        self._app = app
        self._config = config
        self._parameter_buffer = parameter_buffer
        self._bus = bus
        self._wifi_scan_handler = wifi_scan_handler
        self._health_handler = health_handler
        self._attempts = {}  # {ip: (count, last_time)} - хранилище неуспешных попыток авторизации.

        self._board_data = {"info": {k: None for k in ["IP-address", "Platform", "Chip Frequency", "Device ID", "Version", "Radar version"]}}
        self._events_list = {k: None for k in ["card", "distance", "wifi_rssi", "uptime", "ram_percent"]}


    # Конструктор web-страницы.
    def __web_page(self, r, w, events=True, path='index.html', data=None):
        try:
            if data is None:
                data = {}

            client_id = self._hash_password(r.headers['user-agent']) # идентификация клиента по user-agent.
            if self._is_blocked(client_id):
                self.__send_403(w)
                return False

            if not self._auth_basic(r):
                self._register_fail(client_id)
                utime.sleep_ms(300)
                self.__send_401(w)
                return False

            self.__send_200(w, events, path, data)
            return True
        except Exception as e:
           print(f"Ошибка конструктора web-страницы: {e}")

    def __send_401(self, w):
        w.write(b'HTTP/1.1 401 Unauthorized\r\n')
        w.write(b'WWW-Authenticate: Basic , charset="UTF-8"')

    def __send_403(self, w):
        w.write(b'HTTP/1.1 403 Forbidden\r\n')

    def __send_200(self, w, events, path, data):
        ext = '.' + path.split(".")[-1]
        content_type = self.MIME_TYPES.get(ext, "text/plain")
        w.write(b'HTTP/1.1 200 OK\r\n')
        w.write(b'Content-Type: ' + content_type.encode() + b'; charset=utf-8\r\n')

        if ext != '.html':
            w.write(b'Cache-Control: public, max-age=31536000, immutable\r\n')  # кеширование статики.

        w.write(b'\r\n')

        if ext == '.html':
            self.__page_wrapper(w, events, path, data)
        else:
            self.__read_file(w, self.PATH_HTML + '/' + path)

    def __page_wrapper(self, w, events, path, data):
        self.__read_file(w, self.PATH_HTML + '/' + 'header.html')
        if path != 'index.html':
            self.__read_file(w, self.PATH_HTML + '/' + 'menu.html')
        for key in data:
            w.write(b'<script>const ' + key + ' = ' + str(data[key]) + ';</script>\r\n')
        self.__read_file(w, self.PATH_HTML + '/' + path)
        if events:
            self.__read_file(w, self.PATH_HTML + '/' + 'status_bar.html')
        self.__read_file(w, self.PATH_HTML + '/' + 'footer.html')

    def __read_file(self, w, path):
        try:
            with open(path, "rb") as f:
                while True:
                    chunk = f.read(512)
                    if not chunk:
                        break
                    w.write(chunk)
        except OSError:
            w.write(b'File not found: ' + path)
    # -------------------------
    # Обработчик маршрутов
    # -------------------------
    def setup(self):
        web_page = self.__web_page

        # Начальная страница.
        @self._app.route('/')
        async def handler(r, w):
            self._board_data_set()
            web_page(r, w, data=self._board_data)
            print(r.method, r.headers, r.path, r.query)
            await w.drain()

        # Изменение дистанции сенсора.
        @self._app.route('/sensor')
        async def handler(r, w):
            web_page(r, w, path='sensor.html', data={'sensor_value': self._parameter_buffer.get('Radar distance')})
            await w.drain()

        # Сохранение значения дистанции сенсора.
        @self._app.route('/sensor', methods=['POST'])
        async def handler(r, w):
            if self._auth_basic(r):
                body = await r.read(1024)
                form = web.parse_qs(body.decode())
                level = int(form.get('level'))
                if 7 <= level <= 100:
                    self._parameter_buffer.set('Radar distance', level)
            web_page(r, w, events=False, path='sensor_update.html')
            await w.drain()

        # Сканирование сетей WiFi.
        @self._app.route('/wifi')
        async def handler(r, w):
            #ssids = sorted(ssid.decode('utf-8') for ssid, *_ in self._wifi.wlan_sta.scan()) if self._auth_basic(r) else []

            ssids = await self._wifi_scan_handler()
            web_page(r, w, path='wifi.html', data={'ssids': ssids})

            await w.drain()

        # Сохранение сети WiFi.
        @self._app.route('/wifi', methods=['POST'])
        async def handler(r, w):
            web_page(r, w, events=False, path='wifi_update.html')
            if self._auth_basic(r):
                body = await r.read(1024)
                form = web.parse_qs(body.decode())
                ssid = form.get('ssid')
                password = form.get('password')
                if ssid and password:
                    await self._wifi_scan_handler(ssid, password)
                await w.drain()

        # Доступ (ключи).
        @self._app.route('/keys')
        async def handler(r, w):
            web_page(r, w, path='keys.html', data={'keys': self._config.get("KEYS")})
            await w.drain()

        # Сохранение ключа.
        @self._app.route('/keys', methods=['POST'])
        async def handler(r, w):
            if self._auth_basic(r):
                body = await r.read(1024)
                form = web.parse_qs(body.decode())
                key = form.get('key')
                if key:
                    self._config.set("KEYS", key)
            web_page(r, w, events=False, path='keys_update.html')
            await w.drain()

        # Удаление ключа.
        @self._app.route('/key_remove', methods=['POST'])
        async def handler(r, w):
            if self._auth_basic(r):
                body = await r.read(1024)
                form = web.parse_qs(body.decode())
                key = form.get('key')
                self._config.delete_item("KEYS", key)
            web_page(r, w, events=False, path='keys_update.html')
            await w.drain()

        # Безопасность.
        @self._app.route('/security')
        async def handler(r, w):
            web_page(r, w, path='security.html')
            await w.drain()

        # Сохранение нового пароля.
        @self._app.route('/security', methods=['POST'])
        async def handler(r, w):
            validate_error = 'ok'
            new = None

            if self._auth_basic(r):
                body = await r.read(1024)
                form = web.parse_qs(body.decode())
                old = form.get('old')
                new = form.get('new')
                confirm = form.get('confirm')
                print(self._config.get("WEB_SERVER_PASSWORD"), old, new)
                if new != confirm or len(new) < 8:
                    validate_error = 'invalid-new'
                if self._config.get("WEB_SERVER_PASSWORD") != old:
                    validate_error = 'invalid-old'
            # Страница формируется перед изменением пароля для отображения сообщения об успехе.
            web_page(r, w, path='security.html', data={'validate': [validate_error]})
            if new and validate_error == 'ok':
                self._config.set("WEB_SERVER_PASSWORD", new)

        # Styles.
        @self._app.route('/styles.css')
        async def handler(r, w):
            web_page(r, w, events=False, path='styles.css')
            await w.drain()

        # Sprite svg.
        @self._app.route('/sprite.svg')
        async def handler(r, w):
            web_page(r, w, events=False, path='sprite.svg')
            await w.drain()

        # Logo image.
        @self._app.route('/logo.webp')
        async def handler(r, w):
            web_page(r, w, events=False, path='logo.webp')
            await w.drain()

        # Favicon.
        @self._app.route('/favicon.ico')
        async def handler(r, w):
            web_page(r, w, events=False, path='favicon.ico')
            await w.drain()

            # Обработчик EventSource.
        @self._app.route('/events')
        async def events_handler(r, w):
            # upgrade connection to EventSource (Server-Sent Events)
            if self._auth_basic(r):
                sse = await web.EventSource.upgrade(r, w)
                while True:
                    try:
                        health = self._health_handler()
                        for key in self._events_list:
                            if key in health:
                                self._events_list[key] = health.get(key)

                            if key in self._parameter_buffer.all():
                                self._events_list[key] = self._parameter_buffer.get(key)

                        await sse.send(json.dumps(self._events_list))

                    except Exception as error:
                        print(f"Ошибка events: {error}")
                        break

                    await asyncio.sleep(5)

    # Ресурсы микроконтроллера.
    def _board_data_set(self):
        # Return bad data in format [{"title": "foo", "value": "bar"}]
        health = self._health_handler()
        for key in self._board_data["info"]:
            self._board_data["info"][key] = self._parameter_buffer.get(key)

        self._board_data["info"]["Device ID"] = health.get("device_id")

    # -------------------------
    # Basic Authenticate
    # -------------------------
    def _auth_basic(self, request):
        """
        Безопасная проверка HTTP Basic авторизации.
        """

        header = request.headers.get("authorization")
        if not header:
            return False

        # защита от очень длинных заголовков
        if len(header) > 200:
            return False

        if not header.startswith("Basic "):
            return False

        try:
            decoded = a2b_base64(header[6:]).decode()
        except Exception:
            return False

        if ":" not in decoded:
            return False

        username, password = decoded.split(":", 1)

        cfg_user = self._config.get("WEB_SERVER_USERNAME")
        cfg_pass = self._config.get("WEB_SERVER_PASSWORD")

        # сравнение пользователя
        if not self._secure_compare(username, cfg_user):
            return False

        # сравнение хеша пароля
        password_hash = self._hash_password(password)

        return self._secure_compare(password_hash, cfg_pass)

    def _secure_compare(self, a, b):
        """
        Защищённое сравнение строк (защита от timing attack).
        """
        if len(a) != len(b):
            return False

        result = 0
        for x, y in zip(a, b):
            result |= ord(x) ^ ord(y)

        return result == 0

    def _hash_password(self, password):
        # h = sha256((self._salt + password).encode())
        # return hexlify(h.digest()).decode()
        return password

    def _is_blocked(self, ip):
        if ip not in self._attempts:
            return False

        count, last_time = self._attempts[ip]

        if count >= self.MAX_ATTEMPTS:
            if utime.time() - last_time < self.BLOCK_TIME:
                return True
            else:
                # сброс после блокировки
                self._attempts[ip] = (0, 0)
        return False

    def _register_fail(self, ip):
        now = utime.time()
        count, _ = self._attempts.get(ip, (0, 0))
        self._attempts[ip] = (count + 1, now)
        self._keep_top()

    def _register_success(self, ip):
        if ip in self._attempts:
            del self._attempts[ip]

    def _keep_top(self, n=50):
        while len(self._attempts) > n:
            oldest = min(self._attempts, key=lambda k: self._attempts[k][1])
            del self._attempts[oldest]