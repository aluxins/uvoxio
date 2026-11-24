# Standard MicroPython ESP32 modules and dependencies
include("$(PORT_DIR)/boards/manifest.py")

# Uvoxio framework
package("uvoxio", base_path="../../packages")

# Example application
package("example_app", base_path="../../packages")

# Frozen production entry point (uvoxio_start.py at packages/uvoxio_start.py)
freeze("../../packages", "uvoxio_start.py")
