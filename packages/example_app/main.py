import gc

from uvoxio.core.helpers import print_heap
from uvoxio.core.parameter_buffer import ParameterBuffer
from uvoxio.core.supervisor import Supervisor
from uvoxio.lib.secure_config import SecureConfig
from example_app.app.config import CONFIG
from example_app.web.routes import Routes

gc.collect()
print_heap("BOOT")

# ---------------------------------------------------
# Core initialization.
# ---------------------------------------------------

DEBUG = CONFIG.get("Debug", False)

settings = SecureConfig(
    CONFIG.get("SecureConfig"),
    debug=DEBUG
)

params = ParameterBuffer(
    debug=DEBUG
)

sup = Supervisor(
    config=CONFIG,
    settings=settings,
    params=params,
    timeout=8000,
    debug=DEBUG
)

# ---------------------------------------------------
# Registration of services.
# ---------------------------------------------------

sup.register("uvoxio.services.zigbee_service.ZigbeeService")
sup.register("uvoxio.services.wifi_service.WiFiService")
sup.register("uvoxio.services.web_service.WebService", Routes)
sup.register("uvoxio.services.mqtt_service.MQTTService")
sup.register("uvoxio.services.blinky_service.BlinkyService")
sup.register("uvoxio.services.ntp_service.NtpService")
sup.register("example_app.app.device_app.APPService")

# ---------------------------------------------------
# Main.
# ---------------------------------------------------

async def main():

    await sup.run()
