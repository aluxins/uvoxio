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

BOARD_DIR="$UVOXIO_ROOT/firmware/boards/$UVOXIO_BOARD"
BOARD_CONFIG="$BOARD_DIR/board.env"
if [[ ! -f "$BOARD_CONFIG" ]]; then
    echo "ERROR: unsupported board '$UVOXIO_BOARD' (missing $BOARD_CONFIG)" >&2
    return 2
fi

# board.env is a trusted project configuration file.
set -a
source "$BOARD_CONFIG"
set +a

: "${BOARD_ID:=$UVOXIO_BOARD}"
: "${BUILD_DIR:=$UVOXIO_ROOT/build/$UVOXIO_BOARD}"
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

MICROPY_BOARD_DIR="$MICROPY_DIR/ports/esp32/boards/$MICROPY_BOARD"
MICROPY_BUILD_DIR="$MICROPY_DIR/ports/esp32/build-$MICROPY_BOARD"
VFS_DIR="$BUILD_DIR/vfs"
ROMFS_DIR="$BUILD_DIR/romfs"
FIRMWARE_DIR="$BUILD_DIR/firmware"
VFS_IMAGE="$VFS_DIR/vfs.bin"
ROMFS_IMAGE="$ROMFS_DIR/$ROMFS_FILENAME"
FIRMWARE_IMAGE="$FIRMWARE_DIR/firmware.bin"
PARTITION_TABLE_BIN="$MICROPY_BUILD_DIR/partition_table/partition-table.bin"
RELEASE_ROOT="$UVOXIO_ROOT/build/release"

# Required configuration checks.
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

export UVOXIO_ROOT UVOXIO_BOARD BOARD_ID BOARD_NAME BOARD_DIR BOARD_CONFIG
export MICROPY_BOARD MICROPY_BOARD_DIR MICROPY_BUILD_DIR
export BUILD_DIR VFS_DIR ROMFS_DIR FIRMWARE_DIR VFS_IMAGE ROMFS_IMAGE FIRMWARE_IMAGE
export PARTITION_TABLE_CSV PARTITION_TABLE_BIN RELEASE_ROOT ROMFS_SOURCE FROZEN_MANIFEST
export FLASH_SIZE BOOTLOADER_OFFSET FIRMWARE_IMAGE_OFFSET FIRMWARE_OFFSET PARTITION_TABLE_OFFSET ROMFS_OFFSET ROMFS_SIZE
export VFS_OFFSET VFS_SIZE VFS_BLOCK_SIZE VFS_BLOCK_COUNT VFS_TYPE
export VFS_BLOCK_CYCLES VFS_READ_SIZE VFS_PROG_SIZE VFS_CACHE_SIZE VFS_LOOKAHEAD_SIZE
export ROMFS_FILENAME
