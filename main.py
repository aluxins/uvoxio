from lib.ld2402 import LD2402
#from lib.mfrc522 import MFRC522
from lib.mfrc522_async import MFRC522
from lib.wifi_manager import WifiManager
from lib.secure_config import SecureConfig
from lib.blinky import Blinky
import utime

import uasyncio as asyncio
import random
from ubinascii import hexlify
from uhashlib import sha256
from machine import Pin, UART, SPI, unique_id, reset, freq
from sys import platform
import os
import gc
import time

from services.http_service import http_service

_start_time = time.ticks_ms()
VERSION = "1.0.1"
PRODUCT_SALT = b'K7S$ha9Ne'
DEBUG = True

# Настройки по умолчанию.
default_config = {
    "AP_SSID": "Guardix_" + str(random.randrange(999)) + ("".join("{:02X}".format(b) for b in unique_id()))[4:6],
    "AP_PASSWORD": "12345678",
    "STA_SSID": "",
    "STA_PASSWORD": "",
    "WEB_SERVER_USERNAME": "admin",
    "WEB_SERVER_PASSWORD": "password",
    "KEYS": []
}

# Тайминги индикатора.
list_blinky = {
    "1_card_reader":    [0.1, 0.1],
    "2_wifi_connect":   [0.3, 5],
    "3_wifi_at_mode":   [0.3, 0.3],
    "9_default":        [5, 1]
}


# -------------------------
# Config
# Secret password для шифрования файлов конфигурации устройства.
# Комбинация unique_id устройства + product secret.
# -------------------------
def device_secret():
    uid = unique_id()
    h = sha256(uid + PRODUCT_SALT)
    return hexlify(h.digest())

def config_init():
    cfg = SecureConfig("config", device_secret())
    for key, value in default_config.items():
        if not cfg.get(key):
            cfg.set(key, value)
    utime.sleep_ms(500)
    if DEBUG: print(cfg.data)
    return cfg

# Config init.
config = config_init()

# WiFi config handler.
def wifi_config_handler():
    global config
    if config.get("STA_SSID"):
        return {config.get("STA_SSID"): config.get("STA_PASSWORD")}
    return {}
wifi = WifiManager(wifi_config_handler, ssid = config.get("AP_SSID"), password = config.get("AP_PASSWORD"), debug = DEBUG)

# Pin led.
led_pin_board = Pin(8, Pin.OUT)


# -------------------------
# 24G mm wave radar induction module.
# -------------------------
uart = UART(1, 115200, tx=Pin(1), rx=Pin(2))
sensor = LD2402(uart)


# -------------------------
# RFID reader.
# -------------------------
spi = SPI(1, baudrate=2000000, polarity=0, phase=0, sck=Pin(4, Pin.OUT), mosi=Pin(6, Pin.OUT), miso=Pin(5))
spi.deinit()
spi.init()
reader = MFRC522(spi=spi, cs=Pin(7), rst=Pin(10))
#reader = MFRC522(spi, cs=Pin(7), rst=Pin(10), irq=Pin(3))



class WebEvents:
    def __init__(self):
        self._data = {}
        
    def set(self, k, v):
        if self._data.get(k) == v:
            return
        self._data[k] = v
        
    def get(self, k, default=None):
        return self._data.get(k, default)
    
    def data(self):
        return self._data

web_events = WebEvents()

# Сравнение версий. v1 > v2 = True
def version_compare(v1, v2):
    p1 = v1.split('.')
    p2 = v2.split('.')

    for i in range(max(len(p1), len(p2))):
        a = int(p1[i]) if i < len(p1) else 0
        b = int(p2[i]) if i < len(p2) else 0
        if a != b:
            return a > b

    return False



# Blinky init.
blinky = Blinky(led_pin_board, list_blinky, DEBUG)



from core.event_bus import EventBus

from services.radar_service import radar_service
from services.reader_service import reader_service
from services.wifi_service import wifi_service

from app.device_app import device_app
from core.health import health_report
from core.supervisor import Supervisor
from services.blinky_service import blinky_service



bus = EventBus()

radar = LD2402(uart)



class ParameterBuffer:
    def __init__(self):
        self._data = {}
    def set(self, k, v):
        if self.get(k) != v:
            self._data[k] = v
            if DEBUG: print("Set parameter buffer", k, v)
    def get(self, k, default=None):
        return self._data.get(k, default)
    def all(self):
        return self._data
parameter_buffer = ParameterBuffer()

parameter_buffer.set('Version', VERSION)
parameter_buffer.set('Platform', platform)
parameter_buffer.set("Chip Frequency", f"{freq() // 1_000_000}MHz")

def wifi_config_handler():
    if config.get("STA_SSID"):
        return {config.get("STA_SSID"): config.get("STA_PASSWORD")}
    return {}

from core.profiler import Profiler
profiler = Profiler()
sup = Supervisor(profiler, 8000, DEBUG)
async def main():
    '''
    global blinky
    global parameter_buffer

    parameter_buffer.set('Platform', platform)
    parameter_buffer.set("ChipFrequency", f"{freq() // 1_000_000}MHz")

    if DEBUG: print(parameter_buffer.get('Sensor-distance'))

    if DEBUG: print('init blinking')
    blinky.run()
    blinky.start("default")

    if DEBUG: print('run wifi')
    wm.connect()

    if DEBUG: print('init reader')
    #loop.create_task(reader_init())
    reader_run()

    # Radar.
    await sensor_init()
    sensor_run()

    sensor_distance_init()

    await asyncio.sleep_ms(2000)

    #loop.create_task(app.serve())
    await app.serve()



    flag = False
    while True:

        if wm.is_connected() and wm.wlan_ap.active():
            wm.wlan_ap.active(False)
            await asyncio.sleep(5)
            reset()

        ip_address = wm.get_address()[0]
        parameter_buffer.set('IP-address', ip_address)
        parameter_buffer.set('Device-version', VERSION)

        if ip_address == '0.0.0.0':
            blinky.start("wifi_at_mode")
            blinky.stop("wifi_connect")
        else:
            blinky.start("wifi_connect")
            blinky.stop("wifi_at_mode")

        if ip_address == '0.0.0.0' and flag:
            flag = False
            if DEBUG: print('Disconnected!')
        elif ip_address != '0.0.0.0' and not flag:
            flag = True
            if DEBUG: print(f'Connected! {wm.get_address()}')

        h = health_report()
        web_events.set("up", format_uptime(h["uptime"]))
        web_events.set("ram", f'{int(h["ram_used"] * 100 / h["ram_total"])}%')
        web_events.set("rssi", h["wifi_rssi"])

        # Сбор мусора.
        gc.collect()
        gc.threshold(gc.mem_free() // 4 + gc.mem_alloc())

        await asyncio.sleep(0)'''

    sup.register("blinky",  blinky_service, bus, profiler, blinky)
    sup.register("wifi",    wifi_service,   bus, profiler, parameter_buffer, wifi)
    sup.register("radar",   radar_service,  bus, profiler, radar, parameter_buffer)
    sup.register("reader",  reader_service, bus, profiler, reader)
    sup.register("http",    http_service,   bus, profiler, config, parameter_buffer, wifi)
    sup.register("app",     device_app,     bus, profiler, blinky, parameter_buffer)

    await asyncio.create_task(sup.run())

    '''print("App")
    create_task("app", device_app(bus, parameter_buffer))
    print("Wifi")
    create_task("wifi", wifi_service(bus, config, wm))
    print("Radar")
    create_task("radar", radar_service(bus, radar, parameter_buffer))
    print("Reader")
    create_task("reader", reader_service(bus, reader))
    print("Http")
    create_task("http", http_service(bus, config, parameter_buffer, wm))'''

if __name__ == "__main__":
    asyncio.run(main())



'''# Создание цикла обработки событий.
loop = asyncio.get_event_loop()

# Создание задачи для запуска основной функции.
loop.create_task(main())


try:
    # Запуск бесконечного цикла обработки событий.
    loop.run_forever()
except Exception as e:
    print(f"Error occurred: {e}")
except KeyboardInterrupt:
    print('Program Interrupted by the user')'''
    
