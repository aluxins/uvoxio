import gc
import os
import time

from machine import unique_id

_start_time = time.ticks_ms()

def format_uptime(sec):
    d = sec // 86400
    h = (sec % 86400) // 3600
    m = (sec % 3600) // 60
    #s = sec % 60
    return "%dd %02d:%02d" % (d, h, m)

def health_report(wm, version=None):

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
    uptime = time.ticks_diff(time.ticks_ms(), _start_time) // 1000

    # WiFi
    rssi = None
    if wm.is_connected():
        try:
            rssi = wm.wlan_sta.status("rssi")
        except Exception as e:
            print(e)

    # Device ID
    uid = unique_id()
    uid_hex = "".join("%02x" % b for b in uid)

    return {
        "version": version,
        "device_id": uid_hex,
        "uptime": uptime,
        "ram_total": total,
        "ram_used": used,
        "ram_free": free,
        "ram_percent": round(used / total * 100),
        "flash_total": total_flash,
        "flash_free": free_flash,
        "wifi_rssi": rssi
    }