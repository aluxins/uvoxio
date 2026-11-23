import asyncio
from machine import Pin, UART, SPI

from uvoxio.core.parameter_buffer import ParameterBuffer
from uvoxio.core.supervisor import Supervisor
from uvoxio.lib.secure_config import SecureConfig

from uvoxio.services.blinky_service import BlinkyService
from uvoxio.services.http_service import HTTPService
from uvoxio.services.mqtt_service import MQTTService
from uvoxio.services.wifi_service import WiFiService
from uvoxio.services.ntp_service import NtpService

from example_app.app.device_app import APPService
from example_app.app.config import CONFIG

from example_app.drivers.ld2402 import LD2402
from example_app.drivers.mfrc522 import MFRC522

from example_app.services.radar_service import RadarService
from example_app.services.reader_service import ReaderService
from example_app.web.routes import Routes

DEBUG = CONFIG.get("Debug", False)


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
    CONFIG,
    settings,
    params,
    8000,
    DEBUG
)

# ---------------------------------------------------
# Registration of services.
# ---------------------------------------------------

sup.register(
    HTTPService,
    Routes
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

"""if __name__ == "__main__":
    asyncio.run(main())"""
