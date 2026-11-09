from core.health import Health
from core.service import Service
from web.routes import Routes
import uasyncio as asyncio
import lib.aioweb as web
from lib.basic_auth import BasicAuth


class HTTPService(Service):

    SLEEP = 10

    DEPENDS = (
        "WiFiService",
    )

    def __init__(self, wifi, **kwargs):

        super().__init__(**kwargs)

        self.wifi = wifi

        self.auth = BasicAuth(
            self.settings.get("WEB_SERVER_USERNAME"),
            self.settings.get("WEB_SERVER_PASSWORD")
        )
        self.client = web.App(
            host='0.0.0.0',
            port=80,
            auth=self.auth
        )

        self.task = None
        self.health = Health()

    async def initialize(self):

        # Server init.
        if not self.client.server:
            self.task = asyncio.create_task(self.client.serve())

        # Routes init.
        routes = Routes(self.client, self.config, self.bus, self.wifi_scan_handler, self.health_handler,
                        self.get_parameters_handler, self.debug)
        await routes.setup()

    async def wifi_scan_handler(self, ssid=None, password=None):

        if ssid:
            connect = await self.wifi.connect(ssid, password)
            # Если новое соединение не успешно, подключаемся к старому соединению.
            if not connect:
                await self.wifi.connect()
                return False
            else:
                # Нужно сохранить данные нового соединения.
                self.config.set("STA_SSID", ssid)
                self.config.set("STA_PASSWORD", password)
                return True
        return sorted(ssid.decode('utf-8') for ssid, *_ in self.wifi.scan())

    def health_handler(self):

        return self.health.report(
            rssi=self.params.get("WiFi rssi")
        )

    def get_parameters_handler(self, name=None, default=None):
        if name:
            return self.params.get(name, default)
        return self.params.all()

    async def step(self):

        pass
