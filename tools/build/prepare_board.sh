#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/load_board.sh"

for file in mpconfigboard.cmake mpconfigboard.h; do
    [[ -f "$BOARD_DIR/$file" ]] || { echo "ERROR: missing $BOARD_DIR/$file" >&2; exit 1; }
done
[[ -d "$MICROPY_BOARD_DIR" ]] || { echo "ERROR: MicroPython board directory not found: $MICROPY_BOARD_DIR" >&2; exit 1; }

install -m 644 "$BOARD_DIR/mpconfigboard.cmake" "$MICROPY_BOARD_DIR/mpconfigboard.cmake"
install -m 644 "$BOARD_DIR/mpconfigboard.h" "$MICROPY_BOARD_DIR/mpconfigboard.h"

# Optional board-specific sdkconfig defaults. The file is copied unchanged;
# mpconfigboard.cmake determines which sdkconfig files MicroPython consumes.
if [[ -f "$BOARD_DIR/sdkconfig.uvosio" ]]; then
    install -m 644 "$BOARD_DIR/sdkconfig.uvosio" "$MICROPY_BOARD_DIR/sdkconfig.uvosio"
fi

# ESP-IDF resolves custom partition CSV files from ports/esp32.
install -m 644 "$PARTITION_TABLE_CSV" "$MICROPY_DIR/ports/esp32/$(basename "$PARTITION_TABLE_CSV")"

echo "Board configuration prepared: $BOARD_ID ($MICROPY_BOARD)"
