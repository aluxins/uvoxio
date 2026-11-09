import network
import uasyncio as asyncio


class WifiManager:

    def __init__(self, handler_config, ssid = 'WifiManager', password = 'password', debug = False):
        self.__validate(ssid, password)
        self.wlan_sta = network.WLAN(network.STA_IF)
        self.wlan_sta.active(True)
        self.wlan_ap = network.WLAN(network.AP_IF)
        self.handler_config = handler_config

        # Set the access point authentication mode to WPA2-PSK.
        self.ap_authmode = 3

        # Prevents the device from automatically attempting to connect to the last saved network without first performing the actions defined in the code.
        self.wlan_sta.disconnect()
        
        # Information messages output.
        self.debug = debug

        self.state = WifiState.DISCONNECTED

    def __validate(self, ssid, password):
        # It checks the length of the Wi-Fi ssid and password, but does not check for prohibited or unsupported characters.
        if len(ssid) > 32:
            raise Exception('The SSID cannot be longer than 32 characters.')
        else:
            self.ap_ssid = ssid

        if len(password) < 8:
            raise Exception('The password cannot be less than 8 characters long.')
        else:
            self.ap_password = password

    def search(self, profiles: dict) -> bool | str:
        """

        Args:
            profiles: {ssid: password}

        Returns:
            SSID WLAN or False.

        """

        try:
            networks = self.scan()
        except Exception as e:
            if self.debug: print("Error scan networks:", e)
            return False

        for ssid, *_ in networks:

            ssid = ssid.decode()

            if ssid in profiles:
                return ssid

        return False

    def scan(self):

        return self.wlan_sta.scan()

    async def connect(self, ssid=None, password=None):
        """
        Attempt to connect to one of the saved Wi-Fi networks.

        Returns:
            bool: True if connected successfully.
        """

        self.disconnect()

        self.state = WifiState.CONNECTING

        profiles = {ssid: password} if ssid is not None \
            else self._read_credentials()

        if profiles:

            ssid = self.search(profiles)

            if ssid:

                password = profiles.get(ssid)

                if password:

                    if await self._wlan_connect(ssid, password):

                        self.state = WifiState.CONNECTED
                        return True

        self.state = WifiState.DISCONNECTED

        if self.debug: print('Could not connect to any WiFi network.')

        return False

    async def _wlan_connect(self, ssid, password):

        if self.debug:
            print("Trying to connect:", ssid)

        self.wlan_sta.connect(ssid, password)

        for _ in range(100):

            if self.wlan_sta.isconnected():

                if self.debug:
                    print("Connected:", self.wlan_sta.ifconfig())

                return True

            await asyncio.sleep_ms(100)

        self.wlan_sta.disconnect()

        return False

    def wlan_check(self, ssid=None):

        profiles = {ssid: ''} if ssid is not None \
            else self._read_credentials()

        if profiles and self.search(profiles):

             return True

        return False

    def disconnect(self):

        if self.wlan_sta.isconnected():
            self.wlan_sta.disconnect()

    async def _soft_reconnect(self):

        self.disconnect()
        await asyncio.sleep_ms(2000)
        await self.connect()
        await asyncio.sleep_ms(500)
        return self.is_connected()

    async def _hard_reconnect(self):

        if self.wlan_sta.active():
            self.wlan_sta.active(False)
        await asyncio.sleep_ms(2000)
        self.wlan_sta.active(True)
        self.wlan_sta.connect()
        await asyncio.sleep_ms(500)
        return self.is_connected()

    async def reconnect(self, hard=False):
        return await self._soft_reconnect() if not hard \
            else await self._hard_reconnect()


    def is_connected(self):

        return self.wlan_sta.isconnected()

    def get_address(self):

        return self.wlan_sta.ifconfig()

    def _read_credentials(self) -> dict:

        return self.handler_config()

    def is_config_mode(self):

        return self.state == WifiState.CONFIG_PORTAL

    def start_ap(self):

        if not self.wlan_ap.active():

            self.wlan_ap.active(True)
            self.wlan_ap.config(
                essid=self.ap_ssid,
                password=self.ap_password,
                authmode=self.ap_authmode,
            )

        if self.wlan_ap.active():

            self.state = WifiState.CONFIG_PORTAL

            return True

        return False

    def stop_ap(self):

        if not self.wlan_ap.active():
            return

        self.wlan_ap.active(False)

    def ap_active(self):

        return self.state == WifiState.CONNECTED and self.wlan_ap.active()

    def status(self, param=None):
        if not self.wlan_sta.isconnected():
            return False

        return self.wlan_sta.status(param) if param is not None \
            else self.wlan_sta.status()


class WifiState:

    DISCONNECTED = 0  # нет подключения
    CONNECTING = 1  # идет попытка подключения
    CONNECTED = 2  # подключение установлено
    CONFIG_PORTAL = 3  # активна точка доступа
