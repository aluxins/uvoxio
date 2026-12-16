import time
import uasyncio as asyncio
import json

from uvoxio.core.helpers import hash_sha256
from uvoxio.lib.aioweb import parse_qs, EventSource
from uvoxio.lib.routes import Routes as BaseRoutes


class Routes(BaseRoutes):

    def __init__(self, **kwargs):

        super().__init__(**kwargs)

        self._board_data = {"info": {k: None for k in [
            "IP-address", "Platform", "Chip Frequency", "Device ID", "Version", "MQTT connection",
            "WiFi connection"
        ]}}
        self._events_list = {k: None for k in ["WiFi connection", "MQTT connection", "wifi_rssi", "uptime", "ram_percent"]}

        # Активное SSE-соединения.
        self._sse_client = None
        self._sse_generation = 0

        self._fs_lock = asyncio.Lock()

        sse_config = self._config.get("web_server").get("sse", {})
        self._status_interval = sse_config.get("status_interval", 30) * 1000
        self._profiler_interval = sse_config.get("profiler_interval", 300) * 1000

    async def _web_page(self, r, w, events=True, path='index.html', data=None):
        """
        Конструктор web-страницы.
        """

        try:
            await self._send_200(w, events, path, data)
            return True
        except Exception as e:
            if self._debug: print(f"Ошибка конструктора web-страницы: {e}")
            return False

    async def _send_200(self, w, events, path, data):

        ext = '.' + path.split(".")[-1]
        content_type = self.MIME_TYPES.get(ext, "text/plain")

        w.write(b'HTTP/1.1 200 OK\r\n')
        w.write(b'Connection: close\r\n')
        w.write(b'Content-Type: ' + content_type.encode() + b'; charset=utf-8\r\n')

        if ext != '.html':
            w.write(b'Cache-Control: public, max-age=31536000, immutable\r\n')
        else:
            w.write(b'Cache-Control: no-cache, no-store\r\n')

        w.write(b'\r\n')

        async with self._fs_lock:
            if ext == '.html':
                await self._page_wrapper(w, events, path, data)
            else:
                await self._read_file(
                    w,
                    self._path_html + '/' + path
                )

    async def _page_wrapper(self, w, events, path, data):
        await self._read_file(w, self._path_html + '/' + 'header.html')
        if path != 'index.html':
            await self._read_file(w, self._path_html + '/' + 'menu.html')
        if data:
            for key in data:
                value = json.dumps(data[key])
                w.write(f'<script>const {key} = {value};</script>\r\n'.encode())
        await self._read_file(w, self._path_html + '/' + path)
        if events:
            await self._read_file(w, self._path_html + '/' + 'status_bar.html')
        await self._read_file(w, self._path_html + '/' + 'footer.html')

    # -------------------------
    # Обработчик маршрутов
    # -------------------------
    async def setup(self):
        web_page = self._web_page

        # Начальная страница.
        @self._client.route('/', auth=True)
        async def handler(r, w):
            self._board_data_set()
            await web_page(r, w, data=self._board_data)
            if self._debug: print(r.method, r.headers, r.path, r.query)
            await w.drain()

        # Zigbee devices.
        @self._client.route('/zigbee', auth=True)
        async def handler(r, w):
            data = {}

            signal = self._get_params('Zigbee Signal')
            if signal:
                data['zigbee_logs'] = signal()

            devices = self._get_params('Zigbee Devices')
            if devices:
                list_devices = devices()
                for device in list_devices.values():
                    device["features"] = list(device["features"])
                data['zigbee_devices'] = list_devices

            await web_page(r, w, path='zigbee.html', data=data)
            await w.drain()

        # Настройки.
        @self._client.route('/settings', auth=True)
        async def handler(r, w):
            await web_page(r, w, path='settings.html', data={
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
            form = parse_qs(body.decode())
            settings = form.get('settings', None)
            if settings:
                self._bus.push(self._bus.EVT_SET_SETTINGS, settings)

            await web_page(r, w, events=False, path='settings_update.html')
            await w.drain()

        # Изменение системного профиля.
        @self._client.route('/system/profile', methods=['POST'], auth=True)
        async def handler(r, w):
            body = await r.read(128)
            form = parse_qs(body.decode())
            profile = form.get("profile")
            allowed = ("configuration", "normal", "maintenance")

            if profile in allowed:
                self._bus.push(self._bus.EVT_PROFILE_REQUEST, profile)

            await web_page(r, w,events=False, path='settings_update.html')
            await w.drain()

        # Сканирование сетей Wi-Fi.
        @self._client.route('/wifi', auth=True)
        async def handler(r, w):
            ssids = self._get_params("WiFi scan")
            await web_page(r, w, path='wifi.html', data={'ssids': await ssids()})
            await w.drain()

        # Сохранение сети Wi-Fi.
        @self._client.route('/wifi', methods=['POST'], auth=True)
        async def handler(r, w):
            await web_page(r, w, events=False, path='wifi_update.html')
            body = await r.read(1024)
            form = parse_qs(body.decode())
            ssid = form.get('ssid')
            password = form.get('password')
            if ssid and password:
                connect = self._get_params("WiFi connect")
                await connect(ssid, password)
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
            form = parse_qs(body.decode())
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
            sse = await EventSource.upgrade(r, w)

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

