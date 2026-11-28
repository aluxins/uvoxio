import gc
import time
import uasyncio as asyncio
import json

from uvoxio.core.helpers import hash_sha256
import uvoxio.lib.aioweb as web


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

    def __init__(self, client, settings, bus, health_handler, get_params_handler, sse_config, path_html="", debug=False):
        self._client = client
        self._settings = settings
        self._bus = bus
        self._health = health_handler
        self._get_params = get_params_handler
        self._sse_config = sse_config
        self._path_html = path_html
        self._debug = debug

        self._board_data = {"info": {k: None for k in [
            "IP-address", "Platform", "Chip Frequency", "Device ID", "Version", "Radar version", "MQTT connection",
            "WiFi connection"
        ]}}
        self._events_list = {k: None for k in ["card_uid", "distance", "wifi_rssi", "uptime", "ram_percent"]}

        # Активное SSE-соединения.
        self._sse_client = None
        self._sse_generation = 0

        self._fs_lock = asyncio.Lock()

        self._status_interval = self._sse_config.get("status_interval", 30) * 1000
        self._profiler_interval = self._sse_config.get("profiler_interval", 300) * 1000

    async def __web_page(self, r, w, events=True, path='index.html', data=None):
        """
        Конструктор web-страницы.
        """

        try:
            await self.__send_200(w, events, path, data)
            return True
        except Exception as e:
            if self._debug: print(f"Ошибка конструктора web-страницы: {e}")
            return False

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
            await self.__read_file(w, self._path_html + '/' + path)
        return

    async def __page_wrapper(self, w, events, path, data):
        async with self._fs_lock:
            await self.__read_file(w, self._path_html + '/' + 'header.html')
            if path != 'index.html':
                await self.__read_file(w, self._path_html + '/' + 'menu.html')
            if data:
                for key in data:
                    value = json.dumps(data[key])
                    w.write(f'<script>const {key} = {value};</script>\r\n'.encode())
            await self.__read_file(w, self._path_html + '/' + path)
            if events:
                await self.__read_file(w, self._path_html + '/' + 'status_bar.html')
            await self.__read_file(w, self._path_html + '/' + 'footer.html')

    async def __read_file(self, w, path):
        try:
            with open(path, "rb") as f:
                while True:
                    chunk = f.read(32)  # Маленький размер для снижения пиковой нагрузки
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
        web_page = self.__web_page

        # Начальная страница.
        @self._client.route('/', auth=True)
        async def handler(r, w):
            self._board_data_set()
            await web_page(r, w, data=self._board_data)
            if self._debug: print(r.method, r.headers, r.path, r.query)
            await w.drain()

        # Изменение дистанции сенсора.
        @self._client.route('/sensor', auth=True)
        async def handler(r, w):
            await web_page(r, w, path='sensor.html', data={'sensor_value': self._get_params('Radar distance')})
            await w.drain()

        # Сохранение значения дистанции сенсора.
        @self._client.route('/sensor', methods=['POST'], auth=True)
        async def handler(r, w):
            body = await r.read(1024)
            form = web.parse_qs(body.decode())
            level = int(form.get('level'))
            if 7 <= level <= 100:
                self._bus.push(self._bus.EVT_SET_RADAR_DISTANCE, level)
            await web_page(r, w, events=False, path='sensor_update.html')
            await w.drain()

        # Настройки.
        @self._client.route('/settings', auth=True)
        async def handler(r, w):
            await web_page(r, w, path='settings.html', data={
                'sensor_value': self._get_params('Radar distance'),
                'mqtt_server': self._settings.get('mqtt_server'),
                'mqtt_port': self._settings.get('mqtt_port'),
                'mqtt_username': self._settings.get('mqtt_username'),
                'mqtt_password': self._settings.get('mqtt_password'),
                'mqtt_keepalive': self._settings.get('mqtt_keepalive'),
            })
            await w.drain()

        # Сохранение настроек.
        @self._client.route('/settings', methods=['POST'], auth=True)
        async def handler(r, w):
            body = await r.read(1024)
            form = web.parse_qs(body.decode())
            settings = form.get('settings', None)
            if settings:
                self._bus.push(self._bus.EVT_SET_SETTINGS, settings)

            await web_page(r, w, events=False, path='settings_update.html')
            await w.drain()

        # Сканирование сетей WiFi.
        @self._client.route('/wifi', auth=True)
        async def handler(r, w):
            ssids = self._get_params("WiFi scan")
            await web_page(r, w, path='wifi.html', data={'ssids': await ssids()})
            await w.drain()

        # Сохранение сети WiFi.
        @self._client.route('/wifi', methods=['POST'], auth=True)
        async def handler(r, w):
            await web_page(r, w, events=False, path='wifi_update.html')
            body = await r.read(1024)
            form = web.parse_qs(body.decode())
            ssid = form.get('ssid')
            password = form.get('password')
            if ssid and password:
                connect = self._get_params("WiFi connect")
                await connect(ssid, password)
            await w.drain()

        # Доступ (ключи).
        @self._client.route('/keys', auth=True)
        async def handler(r, w):
            await web_page(r, w, path='keys.html', data={'keys': self._settings.get("KEYS") if not None else "null"})
            await w.drain()

        # Сохранение ключа.
        @self._client.route('/keys', methods=['POST'], auth=True)
        async def handler(r, w):
            body = await r.read(1024)
            form = web.parse_qs(body.decode())
            key = form.get('key')
            if key:
                self._settings.set("KEYS", key)
            await web_page(r, w, events=False, path='keys_update.html')
            await w.drain()

        # Удаление ключа.
        @self._client.route('/key_remove', methods=['POST'], auth=True)
        async def handler(r, w):
            body = await r.read(1024)
            form = web.parse_qs(body.decode())
            key = form.get('key')
            self._settings.delete_item("KEYS", key)
            await web_page(r, w, events=False, path='keys_update.html')
            await w.drain()

        # Безопасность.
        @self._client.route('/security', auth=True)
        async def handler(r, w):
            await web_page(r, w, path='security.html')
            await w.drain()

        # Сохранение нового пароля.
        @self._client.route('/security', methods=['POST'], auth=True)
        async def handler(r, w):
            validate_error = 'ok'
            new = None

            body = await r.read(1024)
            form = web.parse_qs(body.decode())
            old = hash_sha256(form.get('old'))
            new = hash_sha256(form.get('new'))
            confirm = hash_sha256(form.get('confirm'))

            if new != confirm or len(form.get('new')) < 8:
                validate_error = 'invalid-new'
            if self._settings.get("WEB_SERVER_PASSWORD") != old:
                validate_error = 'invalid-old'
            # Страница формируется перед изменением пароля для отображения сообщения об успехе.
            await web_page(r, w, path='security.html', data={'validate': [validate_error]})
            if new and validate_error == 'ok':
                self._settings.set("WEB_SERVER_PASSWORD", new)
                self._bus.push(self._bus.EVT_SECURITY_PASSWORD, new)
            await w.drain()

        # Styles.
        @self._client.route('/styles.css', auth=True)
        async def handler(r, w):
            await web_page(r, w, events=False, path='styles.css')
            await w.drain()

        # Script JS.
        @self._client.route('/script.js', auth=True)
        async def handler(r, w):
            await web_page(r, w, events=False, path='script.js')
            await w.drain()

        # Sprite svg.
        @self._client.route('/sprite.svg', auth=True)
        async def handler(r, w):
            await web_page(r, w, events=False, path='sprite.svg')
            await w.drain()

        # Logo image.
        @self._client.route('/logo.webp')
        async def handler(r, w):
            await web_page(r, w, events=False, path='logo.webp')
            await w.drain()

        # Favicon.
        @self._client.route('/favicon.ico')
        async def handler(r, w):
            await web_page(r, w, events=False, path='favicon.ico')
            await w.drain()

        # Обработчик EventSource.
        @self._client.route('/events', auth=True)
        async def events_handler(r, w):

            #
            # Закрываем старое SSE соединение.
            #
            if self._client._sse is not None:

                try:
                    await self._client._sse.close()
                except:
                    pass

                self._client._sse = None

            #
            # Создаем новое SSE.
            #
            sse = await web.EventSource.upgrade(r, w)

            self._client._sse = sse

            last_status = time.ticks_ms()
            last_profiler = last_status

            first_run = True

            try:

                while True:

                    #
                    # Если уже существует новое SSE,
                    # завершаем текущую корутину.
                    #
                    if self._client._sse is not sse:
                        break

                    now = time.ticks_ms()

                    #
                    # Статус устройства.
                    #
                    if time.ticks_diff(now, last_status) >= self._status_interval or first_run:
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
                    if time.ticks_diff(now, last_profiler) >= self._profiler_interval:
                        await sse.send(
                            json.dumps(
                                self._get_params(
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

                if self._client._sse is sse:
                    self._client._sse = None

                await sse.close()

    def _events_list_fill(self):
        try:
            health = self._health()
            params = self._get_params()

            for key in self._events_list:

                value = health.get(key)

                if value is not None:
                    self._events_list[key] = value
                    continue

                value = params.get(key)

                if value is not None:
                    self._events_list[key] = value
                    continue

                self._events_list[key] = None

        except Exception as error:
            if self._debug: print(f"Ошибка events: {error}")

    def _board_data_set(self):
        """
        Ресурсы микроконтроллера.
        Return data in format [{"title": "foo", "value": "bar"}]

        """

        health = self._health()
        for key in self._board_data["info"]:
            self._board_data["info"][key] = self._get_params(key)

        self._board_data["info"]["Device ID"] = health.get("device_id")

