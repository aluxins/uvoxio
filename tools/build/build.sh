#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

usage() {
    cat <<EOF
Usage: $0 --board=<board> [--mode=<development|production>] [--zigbee] [--clean-frozen]

Available board configurations:
  $(find "$ROOT/firmware/boards" -mindepth 1 -maxdepth 1 -type d -printf '  %f\n' 2>/dev/null | sort)

Options:
  --board NAME       Target board (required)
  --board=NAME       Target board (required)
  --mode NAME        Build mode: development (default) or production
  --mode=NAME        Build mode: development (default) or production
  --zigbee           Enable Zigbee for a compatible board
  --clean-frozen     Rebuild all frozen Python modules from the manifest
  -h, --help         Show this help

Examples:
  $0 --board=esp32c6 --mode=production
  $0 --board=esp32c6 --mode=production --zigbee
  $0 --board=esp32c6-zigbee --mode=production
EOF
}

BOARD=""
MODE="development"
ZIGBEE_REQUESTED=0
CLEAN_FROZEN=0

while (($#)); do
    case "$1" in
        --board=*) BOARD="${1#*=}" ;;
        --board)
            (($# >= 2)) || { echo "ERROR: --board requires a value" >&2; exit 2; }
            BOARD="$2"; shift ;;
        --mode=*) MODE="${1#*=}" ;;
        --mode)
            (($# >= 2)) || { echo "ERROR: --mode requires a value" >&2; exit 2; }
            MODE="$2"; shift ;;
        --zigbee) ZIGBEE_REQUESTED=1 ;;
        --clean-frozen) CLEAN_FROZEN=1 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "ERROR: unknown argument: $1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

[[ -n "$BOARD" ]] || { echo "ERROR: --board is required" >&2; usage >&2; exit 2; }
case "$MODE" in
    development|production) ;;
    *) echo "ERROR: invalid --mode '$MODE' (use development or production)" >&2; exit 2 ;;
esac

for script_dir in "$ROOT/tools/env" "$ROOT/tools/build"; do
    [[ -d "$script_dir" ]] || {
        echo "ERROR: shell script directory not found: $script_dir" >&2
        exit 1
    }
done

find "$ROOT/tools/env" "$ROOT/tools/build" \
    -type f -name '*.sh' ! -perm -u+x -exec chmod u+x {} +

export UVOXIO_BOARD="$BOARD"
export UVOXIO_MODE="$MODE"
export UVOXIO_ZIGBEE_REQUESTED="$ZIGBEE_REQUESTED"
export UVOXIO_CLEAN_FROZEN="$CLEAN_FROZEN"

source "$ROOT/tools/env/linux.sh"
export UVOXIO_ENV_ACTIVE=1

source "$SCRIPT_DIR/load_board.sh"

printf '\n========================================\n'
printf ' UVOXIO BUILD SYSTEM\n'
printf '========================================\n'
printf 'Board profile: %s\n' "$UVOXIO_BOARD"
printf 'Board: %s (%s)\n' "$BOARD_NAME" "$BOARD_ID"
printf 'MicroPython board: %s\n' "$MICROPY_BOARD"
printf 'Mode: %s\n' "$UVOXIO_MODE"
printf 'Zigbee: %s\n' "$([[ "$ENABLE_ZIGBEE" == "1" ]] && echo enabled || echo disabled)"
printf 'Build directory: %s\n' "$BUILD_DIR"
printf 'MicroPython build: %s\n\n' "$MICROPY_BUILD_NAME"

run_step() {
    local label="$1"; shift
    printf '\n===== %s =====\n\n' "$label"
    "$@"
}

run_step '1/6 PREPARE BOARD' "$SCRIPT_DIR/prepare_board.sh"
run_step '2/6 PREPARE VFS' python "$SCRIPT_DIR/prepare_vfs.py"
run_step '3/6 BUILD VFS' "$SCRIPT_DIR/build_vfs.sh"
run_step '4/6 BUILD ROMFS' "$SCRIPT_DIR/build_romfs.sh"
run_step '5/6 BUILD FIRMWARE' "$SCRIPT_DIR/build_firmware.sh"
run_step '6/6 PACKAGE RELEASE' "$SCRIPT_DIR/package.sh"

printf '\n========================================\n'
printf ' UVOXIO BUILD COMPLETED\n'
printf '========================================\n'
printf 'Variant: %s\n' "$BUILD_VARIANT_ID"
RELEASE_DIR=$(find "$RELEASE_ROOT" -mindepth 1 -maxdepth 1 -type d -name "uvoxio-${BUILD_VARIANT_ID}-*" -printf '%T@ %p\n' | sort -nr | head -n1 | cut -d' ' -f2-)
printf 'Release: %s\n' "${RELEASE_DIR:-not found}"
