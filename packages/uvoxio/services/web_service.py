import os
import uasyncio as asyncio

from uvoxio.core.health import Health
from uvoxio.core.service import Service
import uvoxio.lib.aioweb as web
from uvoxio.lib.routes import Routes


class WebService(Service):

    SLEEP = 10

    DEPENDS = (
        "WiFiService",
    )

    def __init__(self, routes=Routes, **kwargs):

        super().__init__(**kwargs)

        self._routes = routes

        self._web_settings = self.config.get("web_server")

        auth = self._web_settings.get("auth", None)

        self.auth = auth(
            self.settings.get("WEB_SERVER_USERNAME"),
            self.settings.get("WEB_SERVER_PASSWORD")
        ) if auth else None

        self.client = web.App(
            host=self._web_settings.get("host", "0.0.0.0"),
            port=self._web_settings.get("port", 80),
            auth=self.auth,
        )

        self._path_html = self.resolve_html_path()

        self.task = None
        self.health = Health()

    async def initialize(self):

        # Server init.
        if not self.client.server:
            self.task = asyncio.create_task(self.client.serve())

        # Routes init.
        routes = self._routes(self.client, self.settings, self.bus, self.health_handler,
                              self.get_params_handler, self._web_settings.get("sse", {}),
                              path_html=self._path_html, debug=self.debug)
        await routes.setup()

        return True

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

    def resolve_html_path(self):
        """
        Определение доступного каталога статических файлов.
        Зависит от режима сборки - development или production.
        """

        candidates = (
            self.config.get("path_html", "/rom"),
            self.config.get("path_html_fallback", "/lib/example_app/web/html"),
        )

        for path in candidates:
            try:
                os.listdir(path)
                return path
            except OSError:
                pass

        raise OSError("HTML directory not found")
