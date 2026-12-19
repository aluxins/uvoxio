import gc
import os
import time

from uvoxio.core.helpers import device_id

class Health:

    def __init__(self, version=None, debug=False):
        self.debug = debug

        self._start_time = time.ticks_ms()

        self._report = {
            "version": version,
            "device_id": device_id(),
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

        self._report["uptime"] = uptime
        self._report["ram_total"] = total
        self._report["ram_used"] = used
        self._report["ram_free"] = free
        self._report["ram_percent"] = round(used / total * 100)
        self._report["flash_total"] = total_flash
        self._report["flash_free"] = free_flash

        return self._report

    def set(self, key, value):

        if key in self._report:
            self._report[key] = value