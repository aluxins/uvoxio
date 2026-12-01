#!/usr/bin/env bash
# Shared board configuration loader. Source this file from build scripts.

_UVOXIO_BUILD_SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UVOXIO_ROOT="$(cd "$_UVOXIO_BUILD_SCRIPT_DIR/../.." && pwd)"

if [[ "${UVOXIO_ENV_ACTIVE:-0}" != "1" ]]; then
    source "$UVOXIO_ROOT/tools/env/linux.sh"
    export UVOXIO_ENV_ACTIVE=1
fi

: "${UVOXIO_BOARD:=${BOARD:-}}"
if [[ -z "$UVOXIO_BOARD" ]]; then
    echo "ERROR: UVOXIO_BOARD is not set. Run build.sh --board=<name>." >&2
    return 2
fi

BOARD_PROFILE_DIR="$UVOXIO_ROOT/firmware/boards/$UVOXIO_BOARD"
BOARD_CONFIG="$BOARD_PROFILE_DIR/board.env"
BOARD_DIR="$BOARD_PROFILE_DIR"
if [[ ! -f "$BOARD_CONFIG" ]]; then
    echo "ERROR: unsupported board '$UVOXIO_BOARD' (missing $BOARD_CONFIG)" >&2
    return 2
fi

# First load the selected profile to discover optional BASE_BOARD inheritance.
# Board files are trusted project configuration files.
set -a
source "$BOARD_CONFIG"
set +a
PROFILE_BASE_BOARD="${BASE_BOARD:-}"

if [[ -n "$PROFILE_BASE_BOARD" ]]; then
    BASE_BOARD_DIR="$UVOXIO_ROOT/firmware/boards/$PROFILE_BASE_BOARD"
    BASE_BOARD_CONFIG="$BASE_BOARD_DIR/board.env"
    if [[ ! -f "$BASE_BOARD_CONFIG" ]]; then
        echo "ERROR: base board '$PROFILE_BASE_BOARD' not found: $BASE_BOARD_CONFIG" >&2
        return 2
    fi

    # Load base hardware parameters first, then re-apply the profile overrides.
    BOARD_DIR="$BASE_BOARD_DIR"
    set -a
    source "$BASE_BOARD_CONFIG"
    set +a

    BOARD_DIR="$BOARD_PROFILE_DIR"
    BOARD_CONFIG="$BOARD_PROFILE_DIR/board.env"
    set -a
    source "$BOARD_CONFIG"
    set +a
    # Board assets (mpconfigboard files, sdkconfig and partitions) belong to
    # the base hardware board, while BOARD_CONFIG remains the selected profile.
    BOARD_DIR="$BASE_BOARD_DIR"
else
    BASE_BOARD_DIR="$BOARD_PROFILE_DIR"
    BOARD_DIR="$BOARD_PROFILE_DIR"
fi

: "${BOARD_ID:=$UVOXIO_BOARD}"
: "${BOARD_NAME:=$BOARD_ID}"
: "${ROMFS_SOURCE:=$UVOXIO_ROOT/packages/example_app/web/html}"
: "${FROZEN_MANIFEST:=$UVOXIO_ROOT/firmware/common/manifest.py}"
: "${PARTITION_TABLE_CSV:=$BOARD_DIR/partitions.csv}"
: "${VFS_TYPE:=LittleFS2}"
: "${VFS_BLOCK_CYCLES:=100}"
: "${VFS_READ_SIZE:=32}"
: "${VFS_PROG_SIZE:=32}"
: "${VFS_CACHE_SIZE:=128}"
: "${VFS_LOOKAHEAD_SIZE:=32}"
: "${VFS_BLOCK_SIZE:=4096}"
: "${ROMFS_FILENAME:=example_app.romfs}"

# The CLI flag can enable a feature on a base board; a derived profile can
# enable it by setting ENABLE_ZIGBEE=1 in its board.env.
if [[ "${UVOXIO_ZIGBEE_REQUESTED:-0}" == "1" ]]; then
    ENABLE_ZIGBEE=1
else
    ENABLE_ZIGBEE="${ENABLE_ZIGBEE:-0}"
fi

if [[ "$ENABLE_ZIGBEE" == "1" ]]; then
    if [[ "${ZIGBEE_SUPPORTED:-0}" != "1" ]]; then
        echo "ERROR: Zigbee is not supported by board profile '$UVOXIO_BOARD'." >&2
        return 2
    fi
    if [[ "$MICROPY_BOARD" != "ESP32_GENERIC_C6" ]]; then
        echo "ERROR: current uZigbee integration supports ESP32_GENERIC_C6 only." >&2
        return 2
    fi
    # Zigbee needs a larger application slot plus dedicated ZBOSS storage
    # partitions. Keep the ordinary ESP32-C6 layout untouched.
    if [[ -n "${ZIGBEE_PARTITION_TABLE_CSV:-}" ]]; then
        PARTITION_TABLE_CSV="$ZIGBEE_PARTITION_TABLE_CSV"
        ROMFS_OFFSET="${ZIGBEE_ROMFS_OFFSET:?ZIGBEE_ROMFS_OFFSET is required}"
        ROMFS_SIZE="${ZIGBEE_ROMFS_SIZE:?ZIGBEE_ROMFS_SIZE is required}"
        VFS_OFFSET="${ZIGBEE_VFS_OFFSET:?ZIGBEE_VFS_OFFSET is required}"
        VFS_SIZE="${ZIGBEE_VFS_SIZE:?ZIGBEE_VFS_SIZE is required}"
    fi
    if [[ "$BOARD_ID" == *-zigbee ]]; then
        BUILD_VARIANT_ID="$BOARD_ID"
    else
        BUILD_VARIANT_ID="${BOARD_ID}-zigbee"
    fi
else
    ENABLE_ZIGBEE=0
    BUILD_VARIANT_ID="$BOARD_ID"
fi

: "${BUILD_DIR:=$UVOXIO_ROOT/build/$BUILD_VARIANT_ID}"

# Separate MicroPython CMake/sdkconfig caches for Zigbee and non-Zigbee builds.
MICROPY_BUILD_NAME="build-${MICROPY_BOARD}-uvoxio"
if [[ "$ENABLE_ZIGBEE" == "1" ]]; then
    MICROPY_BUILD_NAME="${MICROPY_BUILD_NAME}-zigbee"
fi

MICROPY_BOARD_DIR="$MICROPY_DIR/ports/esp32/boards/$MICROPY_BOARD"
MICROPY_BUILD_DIR="$MICROPY_DIR/ports/esp32/$MICROPY_BUILD_NAME"
VFS_DIR="$BUILD_DIR/vfs"
ROMFS_DIR="$BUILD_DIR/romfs"
FIRMWARE_DIR="$BUILD_DIR/firmware"
VFS_IMAGE="$VFS_DIR/vfs.bin"
ROMFS_IMAGE="$ROMFS_DIR/$ROMFS_FILENAME"
FIRMWARE_IMAGE="$FIRMWARE_DIR/firmware.bin"
PARTITION_TABLE_BIN="$MICROPY_BUILD_DIR/partition_table/partition-table.bin"
RELEASE_ROOT="$UVOXIO_ROOT/build/release"

UZIGBEE_DIR="$UVOXIO_ROOT/vendor/uzigbee"
UZIGBEE_CMAKE="$UZIGBEE_DIR/c_module/micropython.cmake"
ZIGBEE_SDKCONFIG="$BOARD_DIR/features/zigbee/sdkconfig.uzigbee"

for var in BOARD_NAME MICROPY_BOARD FLASH_SIZE PARTITION_TABLE_CSV \
    ROMFS_OFFSET ROMFS_SIZE VFS_OFFSET VFS_SIZE VFS_BLOCK_SIZE \
    VFS_READ_SIZE VFS_PROG_SIZE VFS_CACHE_SIZE VFS_LOOKAHEAD_SIZE \
    BOOTLOADER_OFFSET FIRMWARE_IMAGE_OFFSET FIRMWARE_OFFSET PARTITION_TABLE_OFFSET; do
    if [[ -z "${!var:-}" ]]; then
        echo "ERROR: $var is not defined in $BOARD_CONFIG" >&2
        return 2
    fi
done

if [[ ! -f "$PARTITION_TABLE_CSV" ]]; then
    echo "ERROR: partition table CSV not found: $PARTITION_TABLE_CSV" >&2
    return 2
fi

if (( VFS_SIZE % VFS_BLOCK_SIZE != 0 )); then
    echo "ERROR: VFS_SIZE must be divisible by VFS_BLOCK_SIZE" >&2
    return 2
fi
VFS_BLOCK_COUNT=$((VFS_SIZE / VFS_BLOCK_SIZE))

if [[ "$ENABLE_ZIGBEE" == "1" ]]; then
    if [[ ! -f "$UZIGBEE_CMAKE" ]]; then
        echo "ERROR: uZigbee CMake module not found: $UZIGBEE_CMAKE" >&2
        return 2
    fi
    if [[ ! -f "$ZIGBEE_SDKCONFIG" ]]; then
        echo "ERROR: Zigbee sdkconfig not found: $ZIGBEE_SDKCONFIG" >&2
        return 2
    fi
fi

export UVOXIO_ROOT UVOXIO_BOARD UVOXIO_MODE UVOXIO_ZIGBEE_REQUESTED
export BOARD_ID BOARD_NAME BOARD_DIR BOARD_PROFILE_DIR BOARD_CONFIG BASE_BOARD_DIR
export BUILD_VARIANT_ID ENABLE_ZIGBEE
export MICROPY_BOARD MICROPY_BOARD_DIR MICROPY_BUILD_NAME MICROPY_BUILD_DIR
export BUILD_DIR VFS_DIR ROMFS_DIR FIRMWARE_DIR VFS_IMAGE ROMFS_IMAGE FIRMWARE_IMAGE
export PARTITION_TABLE_CSV PARTITION_TABLE_BIN RELEASE_ROOT ROMFS_SOURCE FROZEN_MANIFEST
export FLASH_SIZE BOOTLOADER_OFFSET FIRMWARE_IMAGE_OFFSET FIRMWARE_OFFSET PARTITION_TABLE_OFFSET ROMFS_OFFSET ROMFS_SIZE
export VFS_OFFSET VFS_SIZE VFS_BLOCK_SIZE VFS_BLOCK_COUNT VFS_TYPE
export VFS_BLOCK_CYCLES VFS_READ_SIZE VFS_PROG_SIZE VFS_CACHE_SIZE VFS_LOOKAHEAD_SIZE
export ROMFS_FILENAME UZIGBEE_DIR UZIGBEE_CMAKE ZIGBEE_SDKCONFIG
export UVOXIO_ENABLE_ZIGBEE="$ENABLE_ZIGBEE"
