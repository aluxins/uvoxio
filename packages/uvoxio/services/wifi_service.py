import socket
from asyncio import sleep_ms

from time import ticks_ms, ticks_diff
from uvoxio.core.service import Service
from uvoxio.lib.wifi_manager import WifiManager


class WiFiService(Service):

    SLEEP = 10_000

    WLAN_TIMEOUT = 60_000

    WLAN_RECONNECT = 30_000
    MAX_RECONNECT = 600_000

    # Pingable gateway port: 80 (WEB), 443 (WEB), 53 (DNS), 123 (NTP), 67 (DHCP).
    GATEWAY_PORTS = [80, 443, 53, 123, 67]

    FAIL_SOFT = 3
    FAIL_HARD = 10
    FAIL_RESET = 30

    def __init__(self, **kwargs):

        super().__init__(**kwargs)
        self.client = WifiManager(
            self.sta_settings_handler,
            ssid=self.settings.get("AP_SSID"),
            password=self.settings.get("AP_PASSWORD"),
            debug=self.debug
        )
        self.gateway = None
        self.ip = None
        self._last_ping = None
        self._ping_interval = int((self.WLAN_TIMEOUT * 2) / 3)

        # Таймер потери сети wlan.
        self._loss_started = None

        # Количество неудачных попыток переподключения к сети.
        self._fail = 0

        # Интервал времени между попытками переподключения к сети.
        self._reconnect = self.WLAN_RECONNECT

    def sta_settings_handler(self):
        if self.settings.get("STA_SSID"):
            return {self.settings.get("STA_SSID"): self.settings.get("STA_PASSWORD")}
        return {}

    async def initialize(self):

        if await self.client.connect():
            self.set_gateway()
            self.ping_update()

            if self.debug: print("Connected to WiFi Gateway.")

        if not self.client.is_connected() and self.client.start_ap():

            if self.debug: print(f'Starting the configuration portal.')

    async def step(self):

        if not self.ready():

            if self._loss_started is None:
                self._loss_started = ticks_ms()

            # Re-connected.
            if ticks_diff(ticks_ms(), self._loss_started) >= self._reconnect:
                if self.client.wlan_check() and await self.reconnect():
                    self.reset_reconnect()
                else:
                    self._loss_started = ticks_ms()

        else:
            self.reset_reconnect()

            if self.client.ap_active():
                self.client.stop_ap()

        self.set_gateway()

        if self.set_ip():
            self.bus.push(self.bus.EVT_IP, self.ip)

        self.bus.push(self.bus.EVT_WIFI_CONNECT, self.ready())

        self.bus.push(self.bus.EVT_WIFI_RSSI, self.client.status("rssi"))

        print("PING", await self.ping(), "| LOSS", self._loss_started, "| FAIL", self._fail)

    def set_ip(self):

        if self.ip != self.client.get_address()[0]:
            self.ip = self.client.get_address()[0]
            return True

        return False

    def set_gateway(self):

        if self.gateway != self.client.get_address()[2]:
            self.gateway = self.client.get_address()[2]
            return True

        return False

    async def ping(self):
        """
        Gateway availability check.

        Returns:
            bool:
        """

        if not self.client.is_connected():
            return False

        if ticks_diff(ticks_ms(), self._last_ping) < self._ping_interval:
            return True

        if self.gateway:

            s = None

            for port in self.GATEWAY_PORTS:

                try:

                    s = socket.socket()
                    s.settimeout(1)
                    s.connect((self.gateway, port))
                    self.ping_update()
                    return True

                except Exception as e:

                    if self.debug: print("Error gateway availability check:", e)

                finally:

                    if s:
                        try:
                            s.close()
                        except:
                            pass

        await sleep_ms(50)

        return False

    def ready(self):

        return self.client.is_connected() and not self.timeout_expired()

    def timeout_expired(self):

        if ticks_diff(ticks_ms(), self._last_ping) > self.WLAN_TIMEOUT:
            return True

        return False

    async def reconnect(self):

        if self.debug: print("Soft restarting WiFi.")

        # Soft reconnect.
        if self._fail < self.FAIL_SOFT:
            if await self.client.reconnect():
                return True

        # Hard reconnect.
        if self.FAIL_SOFT <= self._fail < self.FAIL_RESET:

            if self.debug: print("Hard restarting WiFi.")

            if await self.client.reconnect(hard=True):
                return True

        # Machine reset needed.
        if self._fail >= self.FAIL_RESET:
            self.reboot()

        # Increasing interval.
        if self.FAIL_HARD <= self._fail < self.FAIL_RESET:
            self._reconnect = min(
                self._reconnect * 2,
                self.MAX_RECONNECT
            )

        self._fail += 1

        return False

    def reset_reconnect(self):
        self._fail = 0
        self._loss_started = None
        self._reconnect = self.WLAN_RECONNECT

    def ping_update(self):
        self._last_ping = ticks_ms()

    async def scan(self):

        return self.client.scan()

    async def connect(self, ssid=None, password=None):

        return await self.client.connect(ssid, password)
