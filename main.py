from lib.wifi_manager import WifiManager
from lib.ld2402 import LD2402
from lib.mfrc522 import MFRC522
from lib.routes import Routes
from lib.secure_config import SecureConfig
from lib.blinky import Blinky
import utime
import lib.aioweb as web
import uasyncio as asyncio
import random
from ubinascii import hexlify
from uhashlib import sha256
from machine import Pin, UART, SPI, unique_id, reset, freq
from sys import platform
import os
import gc
import time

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
    "key_reader":   [0.1, 0.1],
    "wifi_connect": [0.3, 5],
    "wifi_at_mode": [0.3, 0.3],
    "default":      [5, 1]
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
    """ if profile:
        s, p = profile
        config.set("STA_SSID", s)
        config.set("STA_PASSWORD", p)"""
    if config.get("STA_SSID"):
        return {config.get("STA_SSID"): config.get("STA_PASSWORD")}
    return {}
wm = WifiManager(wifi_config_handler, ssid = config.get("AP_SSID"), password = config.get("AP_PASSWORD"), debug = DEBUG)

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
reader = MFRC522(spi=spi, rst=10, cs=7)

# Буфер параметров.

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

# Поток данных сенсора.
def sensor_handler(data):
    global web_events
    web_events.set("distance", data["distance_cm"])

# Инициализация сенсора LD2402.
async def sensor_init():
    global parameter_buffer
    if DEBUG: print('Sensor init')
    sensor.set_stream_status(False)
    await asyncio.sleep_ms(500)
    await sensor.enter_config()
    parameter_buffer.set('Sensor-version', await sensor.get_version())
    parameter_buffer.set('Sensor-serial', await sensor.get_serial())
    parameter_buffer.set('Sensor-distance', await sensor.read_param(LD2402.PARAM_MAX_DISTANCE))
    await sensor.set_output_mode("normal")
    await sensor.save_params()
    #if version_compare(parameter_buffer.get('Sensor-version')[1:], '3.3.4'):
    #    await sensor.set_agc()
    await sensor.exit_config()
    await asyncio.sleep_ms(500)

# Запуск потока данных сенсора LD2402.
def sensor_run():
    if DEBUG: print('Run sensor')
    sensor.set_stream_status(True)
    sensor.stream(sensor_handler)

# Запись дистанции обнаружения в памяти сенсора LD2402.
async def sensor_distance_set():
    global parameter_buffer
    buff = parameter_buffer.get('Sensor-distance')
    while True:
        value = parameter_buffer.get('Sensor-distance')
        if value != buff:
            try:
                if DEBUG: print(f'Set sensor {value}')
                buff = await sensor.set_distance(value, stream=True)
                parameter_buffer.set('Sensor-distance', buff)
            except ValueError as error:
                print(error)
        await asyncio.sleep(0)

def sensor_distance_init():
    if DEBUG: print('Run distance init')
    asyncio.create_task(sensor_distance_set())

# Sensor handler.
"""def sensor_distance_handler(value=0):
    global parameter_buffer
    if value:
        if DEBUG: print(f'Set sensor {value}')
        #sensor.set_stream_status(False)  # Остановка потока для сохранения параметров.
        #distance_set = loop.create_task(sensor_distance_set(int(value)))
        #asyncio.create_task(sensor_distance_set(int(value)))
        parameter_buffer.set('Sensor-distance', int(value))
        print(parameter_buffer.get('Sensor-distance'))
        #distance_set.cancel()
        #parameter_buffer['Sensor-distance'] = value
        #sensor.set_stream_status(True)

    return parameter_buffer.get('Sensor-distance')"""

def reader_handler(uid):
    global web_events
    global blinky
    global parameter_buffer

    if uid:
        blinky.start("key_reader")
    else:
        blinky.stop("key_reader")

    if web_events.get("key") != uid:
        web_events.set("key", uid)

'''def uidToString(uid):
    mystring = ""
    for i in uid:
        mystring = "%02X" % i + mystring
    return mystring'''

def reader_run():
    if DEBUG: print('Run reader')
    reader.stream(reader_handler)

async def reader_init():
    global web_events
    global blinky
'''    try:
        reading_time = 0
        while True:
            stat, _ = reader.request(reader.REQIDL)

            if stat == reader.OK:
                stat, uid = reader.anticoll()

                if stat == reader.OK:
                    web_events.set("key", uidToString(uid))
                    reading_time = utime.time()
                    blinky.start("key_reader")

                    data = reader.read_tag_memory()
                    ndef = reader.find_ndef(data)

                    if ndef:
                        parsed = reader.parse_ndef(ndef)
                        print("NDEF:", parsed)
                        print("NDEF:", uidToString(parsed))
                    else:
                        pass
                        #print("No NDEF found")
            if utime.time() - reading_time > 10:
                web_events.set("key", '')

            if stat != reader.OK and blinky.is_active("key_reader"):
                blinky.stop("key_reader")

            await asyncio.sleep(0.1)
    except Exception as error:
        print(error)'''





# Server init.
app = web.App(host='0.0.0.0', port=80)
Routes(app, config, parameter_buffer, wm, web_events)

# Blinky init.
blinky = Blinky(led_pin_board, list_blinky, DEBUG)

def health_report():
    gc.collect()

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
        "version": VERSION,
        "device_id": uid_hex,
        "uptime": uptime,
        "ram_total": total,
        "ram_used": used,
        "ram_free": free,
        "flash_total": total_flash,
        "flash_free": free_flash,
        "wifi_rssi": rssi
    }

def format_uptime(sec):
    d = sec // 86400
    h = (sec % 86400) // 3600
    m = (sec % 3600) // 60
    #s = sec % 60
    return "%dd %02d:%02d" % (d, h, m)

async def main():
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

        await asyncio.sleep(0)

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
    
