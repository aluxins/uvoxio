#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/load_board.sh"

[[ -d "$ROMFS_SOURCE" ]] || { echo "ERROR: ROMFS source directory not found: $ROMFS_SOURCE" >&2; exit 1; }
mkdir -p "$ROMFS_DIR"
export PATH="$(dirname "$MPY_CROSS"):$PATH"
export PYTHONPATH="$MICROPY_DIR/tools/mpremote${PYTHONPATH:+:$PYTHONPATH}"

python -m mpremote romfs --output "$ROMFS_IMAGE" build "$ROMFS_SOURCE"
[[ -s "$ROMFS_IMAGE" ]] || { echo "ERROR: ROMFS image was not generated" >&2; exit 1; }
actual_size=$(stat -c '%s' "$ROMFS_IMAGE")
(( actual_size <= ROMFS_SIZE )) || {
    echo "ERROR: ROMFS image ($actual_size bytes) exceeds partition ($ROMFS_SIZE bytes)" >&2
    exit 1
}
echo "ROMFS build completed: $ROMFS_IMAGE ($actual_size / $ROMFS_SIZE bytes)"
