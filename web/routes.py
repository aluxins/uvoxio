import gc
import time
import lib.aioweb as web
import uasyncio as asyncio
import json
from web.basic_auth import BasicAuth



class Routes:

    PATH_HTML = 'web/html'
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

    def __init__(self, app, config, bus, wifi_scan_handler, health_handler, get_parameters_handler, debug=False):
        self._app = app
        self._config = config
        self._bus = bus
        self._wifi_scan = wifi_scan_handler
        self._health = health_handler
        self._get_parameters = get_parameters_handler
        self._debug = debug

        self._auth = BasicAuth(config.get("WEB_SERVER_USERNAME"), config.get("WEB_SERVER_PASSWORD"))
        self._board_data = {"info": {k: None for k in ["IP-address", "Platform", "Chip Frequency", "Device ID", "Version", "Radar version"]}}
        self._events_list = {k: None for k in ["card", "distance", "wifi_rssi", "uptime", "ram_percent"]}

        # Активное SSE-соединения.
        self._sse_client = None
        self._sse_generation = 0

        self._fs_lock = asyncio.Lock()


    # Конструктор web-страницы.
    async def __web_page(self, r, w, events=True, path='index.html', data=None):
        try:
            client_id = self._auth.hash_password(r.headers['user-agent']) # идентификация клиента по user-agent.
            if self._auth.is_blocked(client_id):
                await self.__send_403(w)
                return False

            if not self._auth.check(r.headers.get("authorization")):
                self._auth.register_fail(client_id)
                await asyncio.sleep_ms(300)
                await self.__send_401(w)
                return False

            await self.__send_200(w, events, path, data)
            return True
        except Exception as e:
           if self._debug: print(f"Ошибка конструктора web-страницы: {e}")

    async def __send_401(self, w):
        w.write(b'HTTP/1.1 401 Unauthorized\r\n')
        w.write(b'Content-Type: text/html; charset=utf-8\r\n')
        w.write(b'WWW-Authenticate: Basic realm="Restricted Content"\r\n')
        w.write(b'\r\n')
        w.write(b'401 Authorization Required')
        return

    async def __send_403(self, w):
        w.write(b'HTTP/1.1 403 Forbidden\r\n')
        w.write(b'Content-Type: text/html; charset=utf-8\r\n')
        w.write(b'\r\n')
        w.write(b'403 Forbidden')
        return

    async def __send_200(self, w, events, path, data):
        ext = '.' + path.split(".")[-1]
        content_type = self.MIME_TYPES.get(ext, "text/plain")
        w.write(b'HTTP/1.1 200 OK\r\n')
        w.write(b'Content-Type: ' + content_type.encode() + b'; charset=utf-8\r\n')

        if ext != '.html':
            w.write(b'Cache-Control: public, max-age=31536000, immutable\r\n') # кеширование статики.
        else:
            w.write(b'Cache-Control: no-cache, no-store\r\n')

        w.write(b'\r\n')

        if ext == '.html':
            await self.__page_wrapper(w, events, path, data)
        else:
            await self.__read_file(w, self.PATH_HTML + '/' + path)
        return

    async def __page_wrapper(self, w, events, path, data):
        async with self._fs_lock:
            await self.__read_file(w, self.PATH_HTML + '/' + 'header.html')
            if path != 'index.html':
                await self.__read_file(w, self.PATH_HTML + '/' + 'menu.html')
            if data:
                for key in data:
                    w.write(b'<script>const ' + key + ' = ' + str(data[key]) + ';</script>\r\n')
            await self.__read_file(w, self.PATH_HTML + '/' + path)
            if events:
                await self.__read_file(w, self.PATH_HTML + '/' + 'status_bar.html')
            await self.__read_file(w, self.PATH_HTML + '/' + 'footer.html')

    async def __read_file(self, w, path):
        try:
            with open(path, "rb") as f:
                while True:
                    chunk = f.read(16)  # Маленький размер для снижения пиковой нагрузки
                    if not chunk:
                        break
                    w.write(chunk)

                    chunk = None
                    gc.collect()
                    await asyncio.sleep_ms(1)

                f.close()
        except OSError:
            w.write(b'File not found: ' + path)
    # -------------------------
    # Обработчик маршрутов
    # -------------------------
    async def setup(self):
        web_page = self.__web_page

        # Начальная страница.
        @self._app.route('/')
        async def handler(r, w):
            self._board_data_set()
            await web_page(r, w, data=self._board_data)
            if self._debug: print(r.method, r.headers, r.path, r.query)
            await w.drain()

        # Изменение дистанции сенсора.
        @self._app.route('/sensor')
        async def handler(r, w):
            await web_page(r, w, path='sensor.html', data={'sensor_value': self._get_parameters('Radar distance')})
            await w.drain()

        # Сохранение значения дистанции сенсора.
        @self._app.route('/sensor', methods=['POST'])
        async def handler(r, w):
            if self._auth.auth_basic(r):
                body = await r.read(1024)
                form = web.parse_qs(body.decode())
                level = int(form.get('level'))
                if 7 <= level <= 100:
                    self._bus.push(self._bus.EVT_SET_RADAR_DISTANCE, level)
            await web_page(r, w, events=False, path='sensor_update.html')
            await w.drain()

        # Сканирование сетей WiFi.
        @self._app.route('/wifi')
        async def handler(r, w):
            #ssids = sorted(ssid.decode('utf-8') for ssid, *_ in self._wifi.wlan_sta.scan()) if self._auth_basic(r) else []

            ssids = await self._wifi_scan()
            await web_page(r, w, path='wifi.html', data={'ssids': ssids})

            await w.drain()

        # Сохранение сети WiFi.
        @self._app.route('/wifi', methods=['POST'])
        async def handler(r, w):
            await web_page(r, w, events=False, path='wifi_update.html')
            if self._auth.auth_basic(r):
                body = await r.read(1024)
                form = web.parse_qs(body.decode())
                ssid = form.get('ssid')
                password = form.get('password')
                if ssid and password:
                    await self._wifi_scan(ssid, password)
                await w.drain()

        # Доступ (ключи).
        @self._app.route('/keys')
        async def handler(r, w):
            await web_page(r, w, path='keys.html', data={'keys': self._config.get("KEYS")})
            await w.drain()

        # Сохранение ключа.
        @self._app.route('/keys', methods=['POST'])
        async def handler(r, w):
            if self._auth.auth_basic(r):
                body = await r.read(1024)
                form = web.parse_qs(body.decode())
                key = form.get('key')
                if key:
                    self._config.set("KEYS", key)
            await web_page(r, w, events=False, path='keys_update.html')
            await w.drain()

        # Удаление ключа.
        @self._app.route('/key_remove', methods=['POST'])
        async def handler(r, w):
            if self._auth.auth_basic(r):
                body = await r.read(1024)
                form = web.parse_qs(body.decode())
                key = form.get('key')
                self._config.delete_item("KEYS", key)
            await web_page(r, w, events=False, path='keys_update.html')
            await w.drain()

        # Безопасность.
        @self._app.route('/security')
        async def handler(r, w):
            await web_page(r, w, path='security.html')
            await w.drain()

        # Сохранение нового пароля.
        @self._app.route('/security', methods=['POST'])
        async def handler(r, w):
            validate_error = 'ok'
            new = None

            if self._auth.auth_basic(r):
                body = await r.read(1024)
                form = web.parse_qs(body.decode())
                old = form.get('old')
                new = form.get('new')
                confirm = form.get('confirm')

                if new != confirm or len(new) < 8:
                    validate_error = 'invalid-new'
                if self._config.get("WEB_SERVER_PASSWORD") != old:
                    validate_error = 'invalid-old'
            # Страница формируется перед изменением пароля для отображения сообщения об успехе.
            await web_page(r, w, path='security.html', data={'validate': [validate_error]})
            if new and validate_error == 'ok':
                self._config.set("WEB_SERVER_PASSWORD", new)

        # Styles.
        @self._app.route('/styles.css')
        async def handler(r, w):
            await web_page(r, w, events=False, path='styles.css')
            await w.drain()

        # Script JS.
        @self._app.route('/script.js')
        async def handler(r, w):
            await web_page(r, w, events=False, path='script.js')
            await w.drain()

        # Sprite svg.
        @self._app.route('/sprite.svg')
        async def handler(r, w):
            await web_page(r, w, events=False, path='sprite.svg')
            await w.drain()

        # Logo image.
        @self._app.route('/logo.webp')
        async def handler(r, w):
            await web_page(r, w, events=False, path='logo.webp')
            await w.drain()

        # Favicon.
        @self._app.route('/favicon.ico')
        async def handler(r, w):
            await web_page(r, w, events=False, path='favicon.ico')
            await w.drain()

        # Обработчик EventSource.
        @self._app.route('/events')
        async def events_handler(r, w):

            #
            # Авторизация.
            #
            if not self._auth.auth_basic(r):
                return

            #
            # Закрываем старое SSE соединение.
            #
            if self._app._sse is not None:

                try:
                    await self._app._sse.close()
                except:
                    pass

                self._app._sse = None

            #
            # Создаем новое SSE.
            #
            sse = await web.EventSource.upgrade(r, w)

            self._app._sse = sse

            #
            # Периоды обновления.
            #
            status_period = (
                    self._get_parameters("SSE status") * 1000
            )

            profiler_period = (
                    self._get_parameters("SSE profiler") * 1000
            )

            last_status = time.ticks_ms()
            last_profiler = last_status

            first_run = True

            try:

                while True:

                    #
                    # Если уже существует новое SSE,
                    # завершаем текущую корутину.
                    #
                    if self._app._sse is not sse:
                        break

                    now = time.ticks_ms()

                    #
                    # Статус устройства.
                    #
                    if time.ticks_diff(now, last_status) >= status_period or first_run:
                        self._events_list_fill()

                        await sse.send(
                            json.dumps(self._events_list),
                            event="status"
                        )

                        last_status = now

                        first_run = False

                    #
                    # Профилировщик.
                    #
                    if time.ticks_diff(now, last_profiler) >= profiler_period:
                        await sse.send(
                            json.dumps(
                                self._get_parameters(
                                    "Profiler report"
                                )
                            ),
                            event="profiler"
                        )

                        last_profiler = now

                    await asyncio.sleep_ms(100)

            except Exception as e:

                if self._debug:
                    print("SSE:", e)

            finally:

                if self._app._sse is sse:
                    self._app._sse = None

                await sse.close()

    def _events_list_fill(self):
        try:
            health = self._health()
            params = self._get_parameters()

            for key in self._events_list:

                value = health.get(key)

                if value is not None:
                    self._events_list[key] = value
                    continue

                value = params.get(key)

                if value is not None:
                    self._events_list[key] = value

        except Exception as error:
            if self._debug: print(f"Ошибка events: {error}")

    # Ресурсы микроконтроллера.
    def _board_data_set(self):
        # Return bad data in format [{"title": "foo", "value": "bar"}]
        health = self._health()
        for key in self._board_data["info"]:
            self._board_data["info"][key] = self._get_parameters(key)

        self._board_data["info"]["Device ID"] = health.get("device_id")

