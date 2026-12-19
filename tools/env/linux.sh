
#!/usr/bin/env bash

# Uvoxio build environment for Linux
# Usage: source tools/env/linux.sh

# Prevent execution instead of sourcing.
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    echo "Error: this script must be sourced:"
    echo "  source tools/env/linux.sh"
    exit 1
fi

# Resolve repository root from this script location.
UVOXIO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

# Source directories.
export UVOXIO_ROOT
export MICROPY_DIR="$UVOXIO_ROOT/build/third_party/micropython"
export ESP_IDF_DIR="$UVOXIO_ROOT/build/third_party/esp-idf"

# ESP-IDF tools location.
export IDF_TOOLS_PATH="$UVOXIO_ROOT/build/esp-idf-tools"

# mpy-cross executable.
export MPY_CROSS="$MICROPY_DIR/mpy-cross/build/mpy-cross"

# Check ESP-IDF installation.
if [[ ! -f "$ESP_IDF_DIR/export.sh" ]]; then
    echo "Error: ESP-IDF export.sh not found:"
    echo "  $ESP_IDF_DIR/export.sh"
    return 1
fi

# Check MicroPython source.
if [[ ! -d "$MICROPY_DIR/ports/esp32" ]]; then
    echo "Error: MicroPython ESP32 port not found:"
    echo "  $MICROPY_DIR/ports/esp32"
    return 1
fi

# Activate ESP-IDF environment.
if ! source "$ESP_IDF_DIR/export.sh"; then
    echo "Error: ESP-IDF environment activation failed."
    return 1
fi

# Check mpy-cross.
if [[ ! -x "$MPY_CROSS" ]]; then
    echo "Warning: mpy-cross executable not found:"
    echo "  $MPY_CROSS"
else
    echo "mpy-cross: $MPY_CROSS"
fi

echo ""
echo "Uvoxio build environment activated."
echo "Project:   $UVOXIO_ROOT"
echo "MicroPython: $MICROPY_DIR"
echo "ESP-IDF:   $IDF_PATH"
echo "IDF tools: $IDF_TOOLS_PATH"
echo ""
