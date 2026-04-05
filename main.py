import uasyncio as asyncio
from utime import sleep_ms
from random import randrange
from ubinascii import hexlify
from uhashlib import sha256
from machine import Pin, UART, SPI, unique_id

from app.device_app import device_app

from config.secure_config import SecureConfig

from core.event_bus import EventRingBuffer
from core.parameter_buffer import ParameterBuffer
from core.profiler import Profiler
from core.supervisor import Supervisor

from lib.blinky import Blinky
from lib.ld2402 import LD2402
from lib.mfrc522 import MFRC522
from lib.wifi_manager import WifiManager

from services.blinky_service import blinky_service
from services.http_service import http_service
from services.radar_service import radar_service
from services.reader_service import reader_service
from services.wifi_service import wifi_service


VERSION = "1.0.1"
PRODUCT_SALT = b'K7S$ha9Ne'
DEBUG = True

# ---------------------------------------------------
# Config init.
# ---------------------------------------------------

# Настройки по умолчанию.
default_config = {
    "AP_SSID": "Guardix_" + str(randrange(999)) + ("".join("{:02X}".format(b) for b in unique_id()))[4:6],
    "AP_PASSWORD": "12345678",
    "STA_SSID": "",
    "STA_PASSWORD": "",
    "WEB_SERVER_USERNAME": "admin",
    "WEB_SERVER_PASSWORD": "password",
    "KEYS": []
}

# Секретный пароль для шифрования файлов конфигурации устройства - комбинация unique_id устройства + product salt.
def device_secret():
    uid = unique_id()
    h = sha256(uid + PRODUCT_SALT)
    return hexlify(h.digest())

def config_init():
    cfg = SecureConfig(device_secret(), "cfg", "config")
    for key, value in default_config.items():
        if not cfg.get(key):
            cfg.set(key, value)
    sleep_ms(500)
    if DEBUG: print(cfg.data)
    return cfg

# Config init.
config = config_init()


# ---------------------------------------------------
# Status indicator.
# ---------------------------------------------------

# Временные интервалы индикатора.
list_blinky = {
    "card_reader":  [1, 0.1, 0.1],
    "wifi_connect": [2, 0.3, 5.0],
    "wifi_at_mode": [3, 0.3, 0.3],
    "default":      [4, 5.0, 1.0]
}

led_pin_board = Pin(8, Pin.OUT)

# Blinky init.
blinky = Blinky(led_pin_board, list_blinky, DEBUG)


# ---------------------------------------------------
# HANDLERS
# ---------------------------------------------------

# Запись дистанции обнаружения в память радара LD2402.
async def set_distance_handler(distance):
    try:
        return await radar.set_distance(distance)
    except ValueError as error:
        print(error)
    return False

# WiFi config handler.
def wifi_config_handler():
    global config
    if config.get("STA_SSID"):
        return {config.get("STA_SSID"): config.get("STA_PASSWORD")}
    return {}

def get_parameters_handler(name=None, default=None):
    if name:
        return parameter_buffer.get(name, default)
    return parameter_buffer.all()


# ---------------------------------------------------
# Wi-Fi.
# ---------------------------------------------------
wifi = WifiManager(wifi_config_handler, ssid = config.get("AP_SSID"), password = config.get("AP_PASSWORD"), debug = DEBUG)


# ---------------------------------------------------
# 24G mm wave radar induction module.
# ---------------------------------------------------
uart = UART(1, 115200, tx=Pin(1), rx=Pin(2))
radar = LD2402(uart)


# ---------------------------------------------------
# RFID reader.
# ---------------------------------------------------
spi = SPI(1, baudrate=2000000, polarity=0, phase=0, sck=Pin(4, Pin.OUT), mosi=Pin(6, Pin.OUT), miso=Pin(5))
spi.deinit()
spi.init()
reader = MFRC522(spi=spi, cs=Pin(7), rst=Pin(10))


# ---------------------------------------------------
# Event bus.
# ---------------------------------------------------
class EventBuffer(EventRingBuffer):
    EVT_CARD_IN = 1
    EVT_CARD_OUT = 2
    EVT_WIFI_CONNECT = 3
    EVT_IP = 4
    EVT_RUNTIME_DISTANCE = 5
    EVT_RADAR_VERSION = 6
    EVT_RADAR_SERIAL = 7
    EVT_RADAR_DISTANCE = 8
    EVT_SET_RADAR_DISTANCE = 9
    EVT_PROFILER_REPORT = 10

bus = EventBuffer()


# ---------------------------------------------------
# Runtime parameter buffer.
# ---------------------------------------------------
parameter_buffer = ParameterBuffer(DEBUG)


# ---------------------------------------------------
# Supervisor + Profiler.
# ---------------------------------------------------
profiler = Profiler()
sup = Supervisor(bus, profiler, 8000, DEBUG)


async def main():

    sup.register("app",     device_app,     bus, profiler, blinky, parameter_buffer, set_distance_handler, VERSION, DEBUG)
    sup.register("blinky",  blinky_service, bus, profiler, blinky)
    sup.register("wifi",    wifi_service,   bus, profiler, wifi)
    sup.register("radar",   radar_service,  bus, profiler, radar)
    sup.register("reader",  reader_service, bus, profiler, reader)
    sup.register("http",    http_service,   bus, profiler, wifi, config, get_parameters_handler)

    await asyncio.create_task(sup.run())


    """    # Сбор мусора.
        gc.collect()
        gc.threshold(gc.mem_free() // 4 + gc.mem_alloc())"""

if __name__ == "__main__":
    asyncio.run(main())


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
    
