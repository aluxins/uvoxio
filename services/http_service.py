from core.health import Health
from core.service import Service
from web.routes import Routes
import uasyncio as asyncio
import lib.aioweb as web


class HTTPService(Service):

    SLEEP = 10

    DEPENDS = (
        "WiFiService",
    )

    def __init__(self, **kwargs):

        super().__init__(**kwargs)

        web_settings = self.config.get("web_server")

        auth = web_settings.get("auth", None)

        self.auth = auth(
            self.settings.get("WEB_SERVER_USERNAME"),
            self.settings.get("WEB_SERVER_PASSWORD")
        ) if auth else None

        self.client = web.App(
            host=web_settings.get("host", "0.0.0.0"),
            port=web_settings.get("port", 80),
            auth=self.auth,
        )

        self.task = None
        self.health = Health()

    async def initialize(self):

        # Server init.
        if not self.client.server:
            self.task = asyncio.create_task(self.client.serve())

        # Routes init.
        routes = Routes(self.client, self.settings, self.bus, self.health_handler,
                        self.get_params_handler, self.debug)
        await routes.setup()

    def health_handler(self):

        return self.health.report(
            rssi=self.params.get("WiFi rssi")
        )

    def get_params_handler(self, name=None, default=None):
        if name:
            return self.params.get(name, default)
        return self.params.all()

    async def step(self):

        pass

