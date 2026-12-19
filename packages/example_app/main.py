import gc

from uvoxio.core.helpers import print_heap
from uvoxio.core.parameter_buffer import ParameterBuffer
from uvoxio.core.supervisor import Supervisor
from uvoxio.lib.secure_config import SecureConfig
from example_app.app.config import CONFIG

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
    timeout=30_000,
    debug=DEBUG
)

print("System profile:", sup.profile)

# ---------------------------------------------------
# Registration of services.
# ---------------------------------------------------

sup.register("uvoxio.services.zigbee_service.ZigbeeService")
sup.register("uvoxio.services.wifi_service.WiFiService")

# Routes and aioweb are loaded only in profiles that include WebService.
if sup.service_enabled("WebService"):
    from example_app.web.routes import Routes
    sup.register("uvoxio.services.web_service.WebService", Routes)
else:
    sup.register("uvoxio.services.web_service.WebService")

sup.register("uvoxio.services.mqtt_service.MQTTService")
sup.register("uvoxio.services.blinky_service.BlinkyService")
sup.register("uvoxio.services.ntp_service.NtpService")
sup.register("uvoxio.services.button_service.ButtonService")
sup.register("example_app.app.app_service.APPService")

# ---------------------------------------------------
# Main.
# ---------------------------------------------------

async def main():

    await sup.run()
