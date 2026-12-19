import network
import uasyncio as asyncio


class WifiManager:
    """
    Wi-Fi STA/AP manager..
    """

    def __init__(
        self,
        handler_config,
        ssid="WifiManager",
        password="password",
        debug=False
    ):
        self.__validate(ssid, password)

        self.wlan_sta = None
        self.wlan_ap = None
        self.handler_config = handler_config
        self.debug = debug
        self.state = WifiState.DISCONNECTED
        self.ap_authmode = 3

        self.initialize()

    def initialize(self):
        try:
            self.wlan_sta = network.WLAN(network.STA_IF)
            self.wlan_sta.active(True)
            self.wlan_sta.disconnect()
            self.state = WifiState.DISCONNECTED
            return True
        except Exception as exc:
            self.wlan_sta = None
            self.state = WifiState.DISCONNECTED
            if self.debug:
                print("WifiManager initialize error:", exc)
            return False

    def __validate(self, ssid, password):
        if ssid is None or len(ssid) > 32:
            raise ValueError("SSID must contain 1..32 characters")
        if password is None or len(password) < 8:
            raise ValueError("Password must contain at least 8 characters")
        self.ap_ssid = ssid
        self.ap_password = password

    def _ensure_sta(self):
        if self.wlan_sta is not None:
            try:
                if self.wlan_sta.active():
                    return True
            except Exception:
                pass
        return self.initialize()

    def search(self, profiles):
        """Return the first SSID in profiles found during scanning."""
        if not profiles or not self._ensure_sta():
            return False

        try:
            networks = self.wlan_sta.scan()
        except Exception as exc:
            if self.debug:
                print("Error scan networks:", exc)
            return False

        for record in networks:
            try:
                ssid = record[0]
                if isinstance(ssid, bytes):
                    ssid = ssid.decode()
                if ssid in profiles:
                    return ssid
            except Exception:
                continue

        return False

    def scan(self):
        if not self._ensure_sta():
            return ()
        return self.wlan_sta.scan()

    async def connect(self, ssid=None, password=None):
        if not self._ensure_sta():
            return False

        self.disconnect()
        self.state = WifiState.CONNECTING

        profiles = (
            {ssid: password}
            if ssid is not None
            else self._read_credentials()
        )

        if not profiles:
            self.state = WifiState.DISCONNECTED
            return False

        selected_ssid = self.search(profiles)
        if selected_ssid is None or selected_ssid is False:
            self.state = WifiState.DISCONNECTED
            if self.debug:
                print("No configured WiFi network found.")
            return False

        selected_password = profiles.get(selected_ssid, "")
        if await self._wlan_connect(selected_ssid, selected_password):
            self.state = WifiState.CONNECTED
            return True

        self.state = WifiState.DISCONNECTED
        if self.debug:
            print("Could not connect to any WiFi network.")
        return False

    async def _wlan_connect(self, ssid, password):
        if not self._ensure_sta():
            return False

        if self.debug:
            print("Trying to connect:", ssid)

        try:
            self.wlan_sta.connect(ssid, password)
            for _ in range(100):
                if self.wlan_sta.isconnected():
                    if self.debug:
                        print("Connected:", self.wlan_sta.ifconfig())
                    return True
                await asyncio.sleep_ms(100)
        except Exception as exc:
            if self.debug:
                print("WiFi connect error:", exc)

        try:
            self.wlan_sta.disconnect()
        except Exception:
            pass
        return False

    def wlan_check(self, ssid=None):
        """Check whether a saved network is visible; scan() is synchronous."""
        profiles = {ssid: ""} if ssid is not None else self._read_credentials()
        return bool(profiles and self.search(profiles))

    def disconnect(self):
        if self.wlan_sta is None:
            return
        try:
            if self.wlan_sta.isconnected():
                self.wlan_sta.disconnect()
        except Exception as exc:
            if self.debug:
                print("WiFi disconnect error:", exc)

    async def _soft_reconnect(self):
        self.disconnect()
        await asyncio.sleep_ms(500)
        return await self.connect()

    async def _hard_reconnect(self):
        if self.wlan_sta is not None:
            try:
                if self.wlan_sta.active():
                    self.wlan_sta.active(False)
            except Exception:
                pass

        await asyncio.sleep_ms(500)

        if not self.initialize():
            return False

        await asyncio.sleep_ms(250)

        return await self.connect()

    async def reconnect(self, hard=False):
        if hard:
            return await self._hard_reconnect()
        return await self._soft_reconnect()

    def is_connected(self):
        if self.wlan_sta is None:
            return False
        try:
            return self.wlan_sta.isconnected()
        except Exception:
            return False

    def get_address(self):
        if not self.is_connected():
            return ("", "", "", "")
        try:
            return self.wlan_sta.ifconfig()
        except Exception:
            return ("", "", "", "")

    def _read_credentials(self):
        if self.handler_config is None:
            return {}
        try:
            result = self.handler_config()
            return result if result else {}
        except Exception as exc:
            if self.debug:
                print("WiFi credentials error:", exc)
            return {}

    def is_config_mode(self):
        return self.state == WifiState.CONFIG_PORTAL

    def start_ap(self):
        try:
            if self.wlan_ap is None:
                self.wlan_ap = network.WLAN(network.AP_IF)

            if not self.wlan_ap.active():
                self.wlan_ap.active(True)
                self.wlan_ap.config(
                    essid=self.ap_ssid,
                    password=self.ap_password,
                    authmode=self.ap_authmode
                )

            if self.wlan_ap.active():
                self.state = WifiState.CONFIG_PORTAL
                return True

        except Exception as exc:
            if self.debug:
                print("Start AP error:", exc)

        return False

    def stop_ap(self):
        if self.wlan_ap is None:
            return False
        try:
            if self.wlan_ap.active():
                self.wlan_ap.active(False)
            if self.is_connected():
                self.state = WifiState.CONNECTED
            else:
                self.state = WifiState.DISCONNECTED
            return True
        except Exception as exc:
            if self.debug:
                print("Stop AP error:", exc)
            return False

    def ap_active(self):
        if self.wlan_ap is None:
            return False
        try:
            return self.wlan_ap.active()
        except Exception:
            return False

    def status(self, param=None):
        if not self.is_connected():
            return False
        try:
            return (
                self.wlan_sta.status(param)
                if param is not None
                else self.wlan_sta.status()
            )
        except Exception:
            return False

class WifiState:
    DISCONNECTED = 0
    CONNECTING = 1
    CONNECTED = 2
    CONFIG_PORTAL = 3
