#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/load_board.sh"
TOOL_DIR="$SCRIPT_DIR/vfs_image"

# build.sh exports UVOXIO_MODE. Keep development as the standalone default.
UVOXIO_MODE="${UVOXIO_MODE:-development}"
case "$UVOXIO_MODE" in
    development|production) ;;
    *) echo "ERROR: Unsupported UVOXIO_MODE='$UVOXIO_MODE' (expected development or production)" >&2; exit 2 ;;
esac

[[ -d "$MICROPY_DIR/lib/littlefs" ]] || { echo "ERROR: MicroPython LittleFS sources not found" >&2; exit 1; }
[[ -f "$VFS_DIR/boot.py" ]] || { echo "ERROR: Missing $VFS_DIR/boot.py" >&2; exit 1; }
if [[ "$UVOXIO_MODE" == "development" ]]; then
    [[ -f "$VFS_DIR/main.py" ]] || { echo "ERROR: Missing $VFS_DIR/main.py (development mode)" >&2; exit 1; }
fi
command -v gcc >/dev/null || { echo "ERROR: gcc not found" >&2; exit 1; }
command -v make >/dev/null || { echo "ERROR: make not found" >&2; exit 1; }

make -C "$TOOL_DIR" MPY_DIR="$MICROPY_DIR" clean all

if [[ "$UVOXIO_MODE" == "development" ]]; then
    echo "Building VFS image in DEVELOPMENT mode (boot.py + main.py)"
    "$TOOL_DIR/vfs-image" \
        "$VFS_IMAGE" \
        "$VFS_DIR/boot.py" \
        "$VFS_DIR/main.py" \
        "$VFS_BLOCK_SIZE" \
        "$VFS_BLOCK_COUNT" \
        "$VFS_READ_SIZE" \
        "$VFS_PROG_SIZE" \
        "$VFS_CACHE_SIZE" \
        "$VFS_LOOKAHEAD_SIZE" \
        "$VFS_BLOCK_CYCLES"
else
    echo "Building VFS image in PRODUCTION mode (boot.py only; no main.py)"
    "$TOOL_DIR/vfs-image" \
        "$VFS_IMAGE" \
        "$VFS_DIR/boot.py" \
        "$VFS_BLOCK_SIZE" \
        "$VFS_BLOCK_COUNT" \
        "$VFS_READ_SIZE" \
        "$VFS_PROG_SIZE" \
        "$VFS_CACHE_SIZE" \
        "$VFS_LOOKAHEAD_SIZE" \
        "$VFS_BLOCK_CYCLES"
fi

actual_size=$(stat -c '%s' "$VFS_IMAGE")
(( actual_size == VFS_SIZE )) || { echo "ERROR: VFS image size $actual_size != configured $VFS_SIZE" >&2; exit 1; }
echo "VFS image ready: $VFS_IMAGE ($actual_size bytes)"
