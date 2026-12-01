# Standard MicroPython ESP32 modules and dependencies
include("$(PORT_DIR)/boards/manifest.py")

# Uvoxio framework
package("uvoxio", base_path="../../packages")

# Example application
package("example_app", base_path="../../packages")

# Frozen production entry point (uvoxio_start.py at packages/uvoxio_start.py)
freeze("../../packages", "uvoxio_start.py")

# Optional uZigbee Python package. The manifest is evaluated on the build host,
# so the build script controls this through the environment.
import os
if os.getenv("UVOXIO_ENABLE_ZIGBEE", "0") == "1":
    freeze("../../vendor/uzigbee/python", "uzigbee")
