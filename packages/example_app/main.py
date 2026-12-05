import gc
#import esp32

from uvoxio.core.helpers import print_heap
from uvoxio.core.parameter_buffer import ParameterBuffer
from uvoxio.core.supervisor import Supervisor
from uvoxio.lib.secure_config import SecureConfig
from example_app.app.config import CONFIG

print_heap("До импорта Routes")
from example_app.web.routes import Routes
print_heap("После импорта Routes")

DEBUG = CONFIG.get("Debug", False)

gc.collect()
print_heap("BOOT")

# ---------------------------------------------------
# Core initialization.
# ---------------------------------------------------

settings = SecureConfig(
    CONFIG.get("SecureConfig"),
    debug=DEBUG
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

"""sup.register("uvoxio.services.zigbee_service.ZigbeeService")"""
sup.register("uvoxio.services.wifi_service.WiFiService")
sup.register("uvoxio.services.web_service.WebService", Routes)
sup.register("uvoxio.services.mqtt_service.MQTTService")
sup.register("example_app.services.radar_service.RadarService")
sup.register("example_app.services.reader_service.ReaderService")
sup.register("uvoxio.services.blinky_service.BlinkyService")
sup.register("uvoxio.services.ntp_service.NtpService")
sup.register("example_app.app.device_app.APPService")

"""sup.register(
    WiFiService
)
sup.register(
    ZigbeeService
)

sup.register(
    WebService,
    Routes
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
)"""

# ---------------------------------------------------
# Main.
# ---------------------------------------------------

async def main():

    await sup.run()

"""if __name__ == "__main__":
    asyncio.run(main())"""
