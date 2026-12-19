#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/load_board.sh"

UVOXIO_MODE="${UVOXIO_MODE:-development}"
case "$UVOXIO_MODE" in
    development|production) ;;
    *)
        echo "ERROR: invalid UVOXIO_MODE: $UVOXIO_MODE (expected development or production)" >&2
        exit 2
        ;;
esac

for cmd in stat sha256sum cp python3; do
    command -v "$cmd" >/dev/null || { echo "ERROR: required command not found: $cmd" >&2; exit 1; }
done
for file in "$FIRMWARE_IMAGE" "$ROMFS_IMAGE" "$VFS_IMAGE" "$PARTITION_TABLE_BIN"; do
    [[ -s "$file" ]] || { echo "ERROR: missing or empty artifact: $file" >&2; exit 1; }
done

# Convert shell arithmetic values to numeric values and validate layout.
firmware_size=$(stat -c '%s' "$FIRMWARE_IMAGE")
romfs_actual_size=$(stat -c '%s' "$ROMFS_IMAGE")
vfs_actual_size=$(stat -c '%s' "$VFS_IMAGE")
partition_table_size=$(stat -c '%s' "$PARTITION_TABLE_BIN")
(( firmware_size <= ROMFS_OFFSET )) || { echo "ERROR: merged firmware image reaches ROMFS partition" >&2; exit 1; }
(( BOOTLOADER_OFFSET <= PARTITION_TABLE_OFFSET && PARTITION_TABLE_OFFSET + partition_table_size <= FIRMWARE_OFFSET )) || { echo "ERROR: partition table overlaps the application start" >&2; exit 1; }
(( FIRMWARE_OFFSET < ROMFS_OFFSET )) || { echo "ERROR: invalid firmware/ROMFS layout" >&2; exit 1; }
(( romfs_actual_size <= ROMFS_SIZE )) || { echo "ERROR: ROMFS exceeds its partition" >&2; exit 1; }
(( vfs_actual_size == VFS_SIZE )) || { echo "ERROR: VFS size mismatch: actual=$vfs_actual_size configured=$VFS_SIZE" >&2; exit 1; }
(( VFS_OFFSET + VFS_SIZE <= FLASH_SIZE )) || { echo "ERROR: VFS exceeds flash capacity" >&2; exit 1; }
(( ROMFS_OFFSET + ROMFS_SIZE <= VFS_OFFSET )) || { echo "ERROR: ROMFS overlaps VFS" >&2; exit 1; }

if [[ -f "$UVOXIO_ROOT/VERSION" ]]; then
    VERSION=$(tr -d '[:space:]' < "$UVOXIO_ROOT/VERSION")
elif git -C "$UVOXIO_ROOT" describe --tags --always >/dev/null 2>&1; then
    VERSION=$(git -C "$UVOXIO_ROOT" describe --tags --always)
else
    VERSION=dev
fi
BUILD_DATE=$(date -u '+%Y-%m-%d %H:%M:%S UTC')
BUILD_ID=$(date -u '+%Y%m%d-%H%M%S')
PACKAGE_NAME="uvoxio-${BUILD_VARIANT_ID}-${VERSION}-${BUILD_ID}"
PACKAGE_DIR="$RELEASE_ROOT/$PACKAGE_NAME"
mkdir -p "$PACKAGE_DIR"

cp "$FIRMWARE_IMAGE" "$PACKAGE_DIR/firmware.bin"
cp "$PARTITION_TABLE_BIN" "$PACKAGE_DIR/partition-table.bin"
cp "$ROMFS_IMAGE" "$PACKAGE_DIR/romfs.bin"
cp "$VFS_IMAGE" "$PACKAGE_DIR/vfs.bin"

# Obtain source versions from the actual checked-out repositories.
MICROPYTHON_VERSION=$(git -C "$MICROPY_DIR" describe --tags --always --dirty 2>/dev/null || echo unknown)
ESP_IDF_VERSION=$(git -C "$ESP_IDF_DIR" describe --tags --always --dirty 2>/dev/null || echo unknown)
FLASH_SIZE_MIB=$((FLASH_SIZE / 1048576))
VFS_BLOCKS=$((VFS_SIZE / VFS_BLOCK_SIZE))

cat > "$PACKAGE_DIR/FLASH_MAP.csv" <<EOF
File,Address,ActualSize,PartitionSize,Description
firmware.bin,$(printf '0x%06X' "$FIRMWARE_IMAGE_OFFSET"),$firmware_size,$((ROMFS_OFFSET)),Merged ESP-IDF image (bootloader, partition table and application)
partition-table.bin,$(printf '0x%06X' "$PARTITION_TABLE_OFFSET"),$partition_table_size,$partition_table_size,Partition table copy (already included in firmware.bin)
romfs.bin,$(printf '0x%06X' "$ROMFS_OFFSET"),$romfs_actual_size,$ROMFS_SIZE,ROMFS application resources
vfs.bin,$(printf '0x%06X' "$VFS_OFFSET"),$vfs_actual_size,$VFS_SIZE,$VFS_TYPE filesystem image
EOF

cat > "$PACKAGE_DIR/BUILD_INFO.txt" <<EOF
Uvoxio firmware release

Version:       $VERSION
Build mode:    $UVOXIO_MODE
Build ID:      $BUILD_ID
Build date:    $BUILD_DATE

Target:        $BOARD_NAME ($BOARD_ID)
Build variant: $BUILD_VARIANT_ID
MicroPython board: $MICROPY_BOARD
Zigbee:        $([[ "$ENABLE_ZIGBEE" == "1" ]] && echo enabled || echo disabled)
Flash:         ${FLASH_SIZE_MIB} MiB

MicroPython:   $MICROPYTHON_VERSION
ESP-IDF:       $ESP_IDF_VERSION

Flash layout:
  Bootloader:  $(printf '0x%06X' "$BOOTLOADER_OFFSET")
  Partitions:  $(printf '0x%06X' "$PARTITION_TABLE_OFFSET")
  Application: $(printf '0x%06X' "$FIRMWARE_OFFSET")

Partition table:
  Address:     $(printf '0x%06X' "$PARTITION_TABLE_OFFSET")
  Size:        ${partition_table_size} bytes

Filesystem:
  VFS:         $VFS_TYPE
  VFS address: $(printf '0x%06X' "$VFS_OFFSET")
  VFS size:    ${vfs_actual_size} bytes
  VFS block:   ${VFS_BLOCK_SIZE} bytes
  VFS blocks:  ${VFS_BLOCKS}

ROMFS:
  Address:     $(printf '0x%06X' "$ROMFS_OFFSET")
  Size:        ${romfs_actual_size} bytes
  Capacity:    ${ROMFS_SIZE} bytes

Artifacts:
  firmware.bin:        ${firmware_size} bytes
  partition-table.bin: ${partition_table_size} bytes
  romfs.bin:           ${romfs_actual_size} bytes
  vfs.bin:             ${vfs_actual_size} bytes
EOF

cat > "$PACKAGE_DIR/README.txt" <<EOF
UVOXIO - $BUILD_VARIANT_ID FIRMWARE RELEASE
$(printf '%*s' "$((${#BOARD_NAME} + 27))" '' | tr ' ' '=')

FLASHING

Use ESP Flash Download Tool or another compatible ESP flashing utility.
Select the $BOARD_NAME target and a module with ${FLASH_SIZE_MIB} MiB Flash.
For a clean installation, erase the entire flash first.

Write these files at the exact addresses:

  firmware.bin  @ $(printf '0x%06X' "$FIRMWARE_IMAGE_OFFSET")
  romfs.bin     @ $(printf '0x%06X' "$ROMFS_OFFSET")
  vfs.bin       @ $(printf '0x%06X' "$VFS_OFFSET")

IMPORTANT

firmware.bin is a merged ESP-IDF image containing the bootloader,
partition table, and MicroPython application with frozen modules.
Do not write partition-table.bin separately when using firmware.bin.
It is included separately only for inspection and verification.
Do not change the flash addresses or omit romfs.bin / vfs.bin.
After programming, reset the device.

FILES

firmware.bin          Merged ESP-IDF firmware image.
partition-table.bin   Separate copy of the partition table.
romfs.bin             Static application resources.
vfs.bin               $VFS_TYPE filesystem; mode: $UVOXIO_MODE.
FLASH_MAP.csv         Flash addresses and artifact/partition sizes.
BUILD_INFO.txt        Build metadata.
SHA256SUMS            SHA-256 checksums of release files.
EOF

(
    cd "$PACKAGE_DIR"
    sha256sum firmware.bin partition-table.bin romfs.bin vfs.bin FLASH_MAP.csv BUILD_INFO.txt README.txt > SHA256SUMS
)

printf '\nRelease package created: %s\n' "$PACKAGE_DIR"
ls -lh "$PACKAGE_DIR"
