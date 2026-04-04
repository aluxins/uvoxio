from core.health import health_report
import lib.aioweb as web
from web.routes import Routes
import uasyncio as asyncio

async def http_service(bus, profiler, wifi, config, get_parameters_handler):

    async def wifi_scan_handler(ssid=None, password=None):
        if ssid:
            connect = wifi.wifi_connect(ssid, password)
            # Если новое соединение не успешно, подключаемся к старому соединению.
            if not connect:
                wifi.connect()
                return False
            else:
                # Нужно сохранить данные нового соединения.
                config.set("STA_SSID", ssid)
                config.set("STA_PASSWORD", password)
                return True
        return sorted(ssid.decode('utf-8') for ssid, *_ in wifi.wlan_sta.scan())

    def health_handler():
        return health_report(wifi)

    # Server init.
    app = web.App(host='0.0.0.0', port=80)
    await app.serve()
    routes = Routes(app, config, bus, wifi_scan_handler, health_handler, get_parameters_handler)
    routes.setup()

    while True:
        await asyncio.sleep_ms(0)