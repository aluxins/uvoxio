#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
source "$SCRIPT_DIR/load_board.sh"

MODE="${UVOXIO_MODE:-development}"
case "$MODE" in
    development|production) ;;
    *) echo "ERROR: invalid UVOXIO_MODE '$MODE'" >&2; exit 2 ;;
esac

[[ -x "$MPY_CROSS" ]] || { echo "ERROR: mpy-cross not found or not executable: $MPY_CROSS" >&2; exit 1; }
[[ -f "$FROZEN_MANIFEST" ]] || { echo "ERROR: frozen manifest not found: $FROZEN_MANIFEST" >&2; exit 1; }
[[ -d "$MICROPY_BOARD_DIR" ]] || { echo "ERROR: board directory not found: $MICROPY_BOARD_DIR" >&2; exit 1; }
mkdir -p "$FIRMWARE_DIR"
export PATH="$(dirname "$MPY_CROSS"):$PATH"

"$SCRIPT_DIR/prepare_board.sh"

# Apply narrowly-scoped, idempotent uZigbee integration patches to the
# MicroPython checkout. No upstream files are replaced wholesale.
if [[ "$ENABLE_ZIGBEE" == "1" ]]; then
    python "$SCRIPT_DIR/prepare_uzigbee.py" --enable --micropython-dir "$MICROPY_DIR"
else
    python "$SCRIPT_DIR/prepare_uzigbee.py" --disable --micropython-dir "$MICROPY_DIR"
fi

MAIN_C="$MICROPY_DIR/ports/esp32/main.c"
MAIN_C_BACKUP="$ROOT/build/.uvoxio/main.c.original"
PATCHER="$SCRIPT_DIR/prepare_micropython.py"
python "$PATCHER" --mode "$MODE" --source "$MAIN_C" --backup "$MAIN_C_BACKUP"

restore_micropython_source() {
    local status=$?
    trap - EXIT
    if [[ "$MODE" == "production" ]]; then
        python "$PATCHER" --mode development --source "$MAIN_C" --backup "$MAIN_C_BACKUP" || {
            echo "ERROR: failed to restore MicroPython main.c after build" >&2
            status=1
        }
    fi
    exit "$status"
}
trap restore_micropython_source EXIT

MAKE_ARGS=(
    "BOARD=$MICROPY_BOARD"
    "BUILD=$MICROPY_BUILD_NAME"
    "FROZEN_MANIFEST=$FROZEN_MANIFEST"
    "-j${BUILD_JOBS:-$(nproc)}"
)
if [[ "$ENABLE_ZIGBEE" == "1" ]]; then
    MAKE_ARGS+=("USER_C_MODULES=$UZIGBEE_CMAKE")
else
    MAKE_ARGS+=("USER_C_MODULES=")
fi

if [[ "${UVOXIO_CLEAN_FROZEN:-0}" == "1" ]]; then
    echo "Refreshing frozen Python modules for $MICROPY_BUILD_NAME"
    rm -rf "$MICROPY_BUILD_DIR/frozen_mpy" "$MICROPY_BUILD_DIR/frozen_content.c"
fi

echo "Building MicroPython firmware for $BUILD_VARIANT_ID ($MICROPY_BOARD), mode=$MODE"
echo "Zigbee: $([[ "$ENABLE_ZIGBEE" == "1" ]] && echo enabled || echo disabled)"
cd "$MICROPY_DIR/ports/esp32"
make "${MAKE_ARGS[@]}"

[[ -s "$MICROPY_BUILD_DIR/firmware.bin" ]] || { echo "ERROR: merged firmware.bin not found in $MICROPY_BUILD_DIR" >&2; exit 1; }
[[ -s "$PARTITION_TABLE_BIN" ]] || { echo "ERROR: partition-table.bin not found: $PARTITION_TABLE_BIN" >&2; exit 1; }
cp "$MICROPY_BUILD_DIR/firmware.bin" "$FIRMWARE_IMAGE"
echo "Firmware build completed: $FIRMWARE_IMAGE ($(stat -c '%s' "$FIRMWARE_IMAGE") bytes)"
