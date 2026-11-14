import uasyncio as asyncio
from machine import Pin, UART, SPI

from app.device_app import APPService
from app.config import CONFIG

from core.parameter_buffer import ParameterBuffer
from core.supervisor import Supervisor

from lib.secure_config import SecureConfig
from drivers.ld2402 import LD2402
from drivers.mfrc522 import MFRC522

from services.blinky_service import BlinkyService
from services.http_service import HTTPService
from services.mqtt_service import MQTTService
from services.radar_service import RadarService
from services.reader_service import ReaderService
from services.wifi_service import WiFiService
from services.ntp_service import NtpService

DEBUG = True


# ---------------------------------------------------
# GPIO and interface configuration
# ---------------------------------------------------

# Status indicator.
led_pin = Pin(23, Pin.OUT, value=1)


# 24G mm wave radar induction module.
uart = UART(
    1,
    115200,
    8,
    None,
    1,
    tx=Pin(4),
    rx=Pin(5),
    txbuf=256,
    rxbuf=512,
    timeout=0,
    timeout_char=10
)

# inp = Pin(3, Pin.IN, Pin.PULL_DOWN)


# RFID reader.
spi = SPI(
    1,
    baudrate=2_000_000,
    polarity=0,
    phase=0,
    sck=Pin(6),
    mosi=Pin(7),
    miso=Pin(2)
)
spi.deinit()
spi.init()

cs = Pin(3, Pin.OUT, value=1)


# ---------------------------------------------------
# Core initialization.
# ---------------------------------------------------

settings = SecureConfig(
    CONFIG.get("SecureConfig"),
    DEBUG
)

params = ParameterBuffer(DEBUG)

sup = Supervisor(
    settings,
    params,
    8000,
    DEBUG
)

# ---------------------------------------------------
# Registration of services.
# ---------------------------------------------------

sup.register(
    HTTPService
)

sup.register(
    WiFiService
)

sup.register(
    MQTTService
)

sup.register(
    RadarService,
    LD2402(
        uart=uart
    )
)

sup.register(
    ReaderService,
    MFRC522(
        spi=spi,
        cs=cs
    )
)

sup.register(
    BlinkyService,
    led_pin
)

sup.register(
    NtpService
)

sup.register(
    APPService
)

# ---------------------------------------------------
# Main.
# ---------------------------------------------------

async def main():

    await sup.run()

if __name__ == "__main__":
    asyncio.run(main())
