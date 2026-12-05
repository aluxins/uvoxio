import socket
from time import ticks_ms, ticks_diff
from uvoxio.core.service import Service
from uvoxio.lib.wifi_manager import WifiManager


class WiFiService(Service):
    """
    Wi-Fi STA service with AP configuration fallback and gateway TCP check.

    TCP check is intentionally retained: it detects cases where the WLAN
    driver reports connected although the gateway is no longer reachable.
    """

    #DEPENDS = ["ZigbeeService"]

    SLEEP = 10_000
    STARTUP_HEAVY = True

    WLAN_TIMEOUT = 60_000
    WLAN_RECONNECT = 30_000
    MAX_RECONNECT = 600_000

    # Pingable gateway port: 80 (WEB), 443 (WEB), 53 (DNS), 123 (NTP), 67 (DHCP).
    GATEWAY_PORTS = (80, 443, 53, 123, 67)
    PING_TIMEOUT = 300       # ms per port attempt
    FAIL_SOFT = 3
    FAIL_HARD = 10
    FAIL_RESET = 30

    # Режимы работы конфигурационной точки доступа.
    AP_MODE_ALWAYS = 1       # AP включается при отсутствии STA.
    AP_MODE_STARTUP = 2      # AP только при отсутствии STA во время запуска.
    AP_MODE_DISABLED = 3     # AP полностью отключена.

    AP_START_DELAY = 30_000  # Задержка перед запуском AP в режиме ALWAYS.
    AP_STARTUP_TIMEOUT = 600_000  # Время работы стартовой AP: 10 минут.
                                  # 0 - время не ограничено.

    def __init__(self, ap_mode=AP_MODE_STARTUP, **kwargs):
        super().__init__(**kwargs)

        if ap_mode not in (
            self.AP_MODE_ALWAYS,
            self.AP_MODE_STARTUP,
            self.AP_MODE_DISABLED,
        ):
            raise ValueError("Invalid WiFi AP mode: %s" % ap_mode)

        self.ap_mode = ap_mode

        self.client = None
        self.gateway = None
        self.ip = None
        self._last_ping = None
        self._ping_interval = int((self.WLAN_TIMEOUT * 2) / 3)
        self._loss_started = None
        self._fail = 0
        self._reconnect = self.WLAN_RECONNECT
        self._port_index = 0
        self._last_state = None
        self._last_rssi = None
        self._client_retry_at = 0
        self._ap_started_at = None

    def sta_settings_handler(self):
        ssid = self.settings.get("STA_SSID")
        if ssid:
            return {ssid: self.settings.get("STA_PASSWORD") or ""}
        return {}

    def _create_client(self):
        if self.client is not None:
            return True

        try:
            self.client = WifiManager(
                self.sta_settings_handler,
                ssid=self.settings.get("AP_SSID"),
                password=self.settings.get("AP_PASSWORD"),
                debug=self.debug
            )
            return True
        except Exception as exc:
            self.client = None
            if self.debug:
                print("WiFi manager creation failed:", exc)
            return False

    async def initialize(self):
        if not self._create_client():
            self._client_retry_at = ticks_ms()
            return True

        try:
            if await self.client.connect():
                self._on_connected()
            elif self.ap_mode == self.AP_MODE_STARTUP:
                self._start_config_ap()
        except Exception as exc:
            if self.debug:
                print("WiFi initialize error:", exc)
            if self.ap_mode == self.AP_MODE_STARTUP:
                self._start_config_ap()

        return True

    def _on_connected(self):
        self.set_gateway()
        #self.set_ip()
        self.ping_update()
        if self.debug:
            print("Connected to WiFi Gateway.")

    def _start_config_ap(self):
        if self.client is None or self.ap_mode == self.AP_MODE_DISABLED:
            return False

        try:
            if self.client.is_connected():
                return False

            if self.client.start_ap():
                self._ap_started_at = ticks_ms()
                if self.debug:
                    print("Starting the configuration portal.")
                return True
        except Exception as exc:
            if self.debug:
                print("Configuration AP start failed:", exc)
        return False

    def _ap_active(self):
        """Проверяет состояние конфигурационного портала."""
        if self.client is None:
            return False

        # Проверяем фактическое состояние интерфейса.
        wlan_ap = getattr(self.client, "wlan_ap", None)
        if wlan_ap is not None:
            try:
                return wlan_ap.active()
            except Exception:
                return False

        # Резервный вариант для другой реализации WifiManager.
        try:
            return self.client.is_config_mode()
        except AttributeError:
            return self._ap_started_at is not None

    def _stop_config_ap(self):
        if self.client is None:
            return
        try:
            if self._ap_active():
                self.client.stop_ap()
        except Exception as exc:
            if self.debug:
                print("Configuration AP stop failed:", exc)
        self._ap_started_at = None

    async def step(self):
        now = ticks_ms()

        if self.client is None:
            if ticks_diff(now, self._client_retry_at) >= 0:
                self._client_retry_at = now + 10_000
                self._create_client()
            return

        connected = self.client.is_connected()
        gateway_ok = False

        if connected:
            gateway_ok = await self.ping()

        ap_active = self._ap_active()

        if connected and gateway_ok:
            self.reset_reconnect()
            if ap_active:
                self._stop_config_ap()

        elif ap_active:
            # Работа портала — штатное состояние. Не перезапускаем STA,
            # пока AP активна: это может оборвать конфигурационную сессию.
            if (
                self.ap_mode == self.AP_MODE_STARTUP
                and self._ap_started_at is not None
                and 0 < self.AP_STARTUP_TIMEOUT <= ticks_diff(now, self._ap_started_at)
            ):
                self._stop_config_ap()
                self._loss_started = now

        else:
            if self._loss_started is None:
                self._loss_started = now

            # В режиме ALWAYS запускаем AP после небольшой задержки,
            # чтобы не реагировать на кратковременные обрывы STA.
            if (
                self.ap_mode == self.AP_MODE_ALWAYS
                and ticks_diff(now, self._loss_started) >= self.AP_START_DELAY
            ):
                if self._start_config_ap():
                    ap_active = True

            # В режиме STARTUP после истечения стартового AP повторно
            # портал не поднимаем. В DISABLED AP не запускается вообще.
            if not ap_active:
                if ticks_diff(now, self._loss_started) >= self._reconnect:
                    if await self.reconnect():
                        self.reset_reconnect()
                        self._on_connected()
                    else:
                        self._loss_started = ticks_ms()

        self.set_gateway()
        if self.set_ip():
            if self.bus is not None:
                self._send_event(self.bus.EVT_IP, self.ip)

        state = self.ready_sta()
        if state != self._last_state:
            self._send_event(self.bus.EVT_WIFI_CONNECT, state)
            self._last_state = state

        rssi = self.client.status("rssi") if state else False
        if rssi != self._last_rssi:
            if self.bus is not None:
                self._send_event(self.bus.EVT_WIFI_RSSI, rssi)
            self._last_rssi = rssi

        if self.debug:
            print(
                "WIFI:",
                "STA =", self.client.is_connected(),
                "AP =", self._ap_active(),
                "STATE =", self.client.state,
                "AP_STARTED =", self._ap_started_at,
                "IP_gateway =", self.gateway,
                "IP_device =", self.ip,
                "| PING:", gateway_ok,
                "LOSS =", self._loss_started,
                "FAIL =", self._fail
            )

    def set_ip(self):
        if self.client is None or not self.client.is_connected():
            self.ip = None
            return False
        address = self.client.get_address()
        current = address[0] if address else ""
        if current and current != self.ip:
            self.ip = current
            return True
        return False

    def set_gateway(self):
        if self.client is None or not self.client.is_connected():
            self.gateway = None
            return False

        address = self.client.get_address()
        current = address[2] if address else ""
        if current and current != self.gateway:
            self.gateway = current
            return True
        return False

    def _send_event(self, event, data):
        if self.bus is not None:
            self.bus.push(event, data)

    async def ping(self):
        """
        Проверяет доступность gateway одним TCP connect за вызов.
        Порты перебираются по кругу, поэтому неудачный порт не блокирует
        event loop серией последовательных таймаутов.
        """
        """if self.client is None or not self.client.is_connected():
            return False

        now = ticks_ms()
        if self._last_ping is not None:
            if ticks_diff(now, self._last_ping) < self._ping_interval:
                return True

        if not self.gateway:
            self.set_gateway()
        if not self.gateway:
            return False"""

        port = self.GATEWAY_PORTS[self._port_index]

        sock = None
        try:
            sock = socket.socket()
            sock.settimeout(self.PING_TIMEOUT / 1000)
            sock.connect((self.gateway, port))
            self.ping_update()
            return True
        except Exception as exc:
            if self.debug:
                print("Gateway TCP check failed:", port, exc)
            self._port_index = (self._port_index + 1) % len(self.GATEWAY_PORTS)
            return False
        finally:
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass

    def ready_sta(self):
        return (
            self.client is not None
            and self.client.is_connected()
            and not self.timeout_expired()
        )

    def timeout_expired(self):
        if self._last_ping is None:
            return True
        return ticks_diff(ticks_ms(), self._last_ping) > self.WLAN_TIMEOUT

    async def reconnect(self):
        if self.client is None:
            return False

        if self.debug:
            print("Soft restarting WiFi.")

        if self._fail < self.FAIL_SOFT:
            if await self.client.reconnect():
                return True

        if self.FAIL_SOFT <= self._fail < self.FAIL_RESET:
            if self.debug:
                print("Hard restarting WiFi.")
            if await self.client.reconnect(hard=True):
                return True

        if self._fail >= self.FAIL_RESET:
            self.reboot()

        if self.FAIL_HARD <= self._fail < self.FAIL_RESET:
            self._reconnect = min(self._reconnect * 2, self.MAX_RECONNECT)

        self._fail += 1
        return False

    def reset_reconnect(self):
        self._fail = 0
        self._loss_started = None
        self._reconnect = self.WLAN_RECONNECT

    def ping_update(self):
        self._last_ping = ticks_ms()

    async def scan(self):
        if self.client is None:
            return ()
        return self.client.scan()

    async def connect(self, ssid=None, password=None):
        if self.client is None:
            return False
        return await self.client.connect(ssid, password)
