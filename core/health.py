import gc
import os
import time
from machine import unique_id


class Health:

    def __init__(self, wifi, version=None, debug=False):
        self.wifi = wifi
        self.debug = debug

        self._start_time = time.ticks_ms()

        # Device ID
        uid = unique_id()
        uid_hex = "".join("%02x" % b for b in uid)

        self._report = {
            "version": version,
            "device_id": uid_hex,
            "uptime": 0,
            "ram_total": 0,
            "ram_used": 0,
            "ram_free": 0,
            "ram_percent": 0,
            "flash_total": 0,
            "flash_free": 0,
            "wifi_rssi": 0
        }

    @staticmethod
    def format_uptime(sec):
        d = sec // 86400
        h = (sec % 86400) // 3600
        m = (sec % 3600) // 60
        s = sec % 60
        return "%dd %02d:%02d:%02d" % (d, h, m, s)

    def report(self):

        # RAM
        free = gc.mem_free()
        used = gc.mem_alloc()
        total = free + used

        # Flash
        stat = os.statvfs("/")
        block = stat[0]
        total_flash = stat[2] * block
        free_flash = stat[3] * block

        # Uptime
        uptime = time.ticks_diff(time.ticks_ms(), self._start_time) // 1000

        # WiFi
        rssi = None
        if self.wifi.is_connected():
            try:
                rssi = self.wifi.wlan_sta.status("rssi")
            except Exception as e:
                if self.debug: print(e)

        self._report["uptime"] = uptime
        self._report["ram_total"] = total
        self._report["ram_used"] = used
        self._report["ram_free"] = free
        self._report["ram_percent"] = round(used / total * 100)
        self._report["flash_total"] = total_flash
        self._report["flash_free"] = free_flash
        self._report["wifi_rssi"] = rssi

        return self._report