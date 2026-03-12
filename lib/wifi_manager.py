import network
import time


class WifiManager:

    def __init__(self, handler_config, ssid = 'WifiManager', password = 'secret', debug = False):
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


    def connect(self):
        if self.wlan_sta.isconnected():
            return
        profiles = self.read_credentials()
        for ssid, *_ in self.wlan_sta.scan():
            ssid = ssid.decode("utf-8")
            if ssid in profiles:
                password = profiles[ssid]
                if self.wifi_connect(ssid, password):
                    if self.wlan_ap.active():
                        self.wlan_ap.active(False)
                    return
        if self.debug: print('Could not connect to any WiFi network. Starting the configuration portal...')
        self.wlan_ap.active(True)
        self.wlan_ap.config(essid = self.ap_ssid, password = self.ap_password, authmode = self.ap_authmode)
    
    def disconnect(self):
        if self.wlan_sta.isconnected():
            self.wlan_sta.disconnect()

    def is_connected(self):
        return self.wlan_sta.isconnected()

    def get_address(self):
        return self.wlan_sta.ifconfig()

    def read_credentials(self):
        return self.handler_config()

    def wifi_connect(self, ssid, password):
        self.disconnect()
        if self.debug: print('Trying to connect to:', ssid)
        self.wlan_sta.connect(ssid, password)
        for _ in range(100):
            if self.wlan_sta.isconnected():
                if self.debug: print('\nConnected! Network information:', self.wlan_sta.ifconfig())
                return True
            else:
                if self.debug: print('.', end='')
                time.sleep_ms(100)
        if self.debug: print('\nConnection failed!')
        self.wlan_sta.disconnect()
        return False