# Board Configurations

*The examples in this document are based on the `ESP32-C6` board. The configurations described are also compatible with other ESP32 boards, provided their specifications are taken into account.*

Uvoxio target-board configurations are stored separately in:

```text
firmware/boards/<board-id>/
```

`board-id` is the Uvoxio configuration identifier passed to the build script through `--board`. It does not have to match the MicroPython board identifier.

## Configuration Contents

A board directory may contain:

- `board.env` — Uvoxio build-system parameters;
- `mpconfigboard.cmake` — inclusion of the MicroPython board configuration and additional ESP-IDF settings;
- `mpconfigboard.h` — board parameters for MicroPython;
- `sdkconfig.uvosio` — additional ESP-IDF settings for a standard build;
- a CSV Flash partition table;
- `features/` — additional board profiles and features, such as Zigbee.

## BOARD_ID and MICROPY_BOARD

These are different identifiers:

- `BOARD_ID` — the name of the directory under `firmware/boards/` and the value passed to `--board`;
- `MICROPY_BOARD` — an existing board target in the MicroPython source tree.

For ESP32-C6:

```bash
BOARD_ID="esp32c6"
MICROPY_BOARD="ESP32_GENERIC_C6"
```

Standard build command:

```bash
./tools/build/build.sh --board=esp32c6
```

## Verified ESP32-C6 Board

The current hardware configuration has been verified on the **WeAct Studio ESP32-C6 Mini** with the following specifications:

- ESP32-C6 microcontroller;
- 4 MiB Flash;
- 40 MHz crystal;
- no external PSRAM;
- MicroPython board target `ESP32_GENERIC_C6`.

The `firmware/boards/esp32c6/` configuration contains the base board parameters, MicroPython board files, and the standard partition table.

The following values are defined in `board.env`:

```bash
BOARD_ID="esp32c6"
BOARD_NAME="ESP32-C6"
MICROPY_BOARD="ESP32_GENERIC_C6"
ZIGBEE_SUPPORTED=1

FLASH_SIZE=$((0x400000))
PARTITION_TABLE_CSV="$BOARD_DIR/partitions-4MiB-uvoxio.csv"

ROMFS_OFFSET=$((0x200000))
ROMFS_SIZE=$((0x020000))
VFS_OFFSET=$((0x220000))
VFS_SIZE=$((0x1E0000))
```

Standard filesystem layout parameters:

- ROMFS: `0x200000`, size `0x020000`;
- VFS LittleFS2: `0x220000`, size `0x1E0000`.

The standard CSV partition table does not contain a separate VFS entry. The MicroPython build used by this project registers the VFS area from the free Flash region after the last partition defined in the table. If the table or registration logic changes, VFS detection and mounting must be verified again on the device.

## ESP32-C6 Profile with Zigbee

A separate profile is provided for Zigbee:

```text
firmware/boards/
├── esp32c6/
│   ├── board.env
│   ├── mpconfigboard.cmake
│   ├── mpconfigboard.h
│   ├── sdkconfig.uvosio
│   ├── partitions-4MiB-uvoxio.csv
│   └── features/
│       └── zigbee/
│           ├── partitions-4MiB-uvoxio-zigbee.csv
│           ├── sdkconfig.uvosio-zigbee
│           └── sdkconfig.uzigbee
└── esp32c6-zigbee/
    └── board.env
```

`firmware/boards/esp32c6-zigbee/board.env` is a profile that inherits the hardware parameters from `esp32c6`:

```bash
BASE_BOARD="esp32c6"
BOARD_ID="esp32c6-zigbee"
BOARD_NAME="ESP32-C6 (Zigbee)"
ENABLE_ZIGBEE=1
```

Zigbee can also be enabled for the base configuration with:

```bash
./tools/build/build.sh --board=esp32c6 --zigbee
```

Or the dedicated profile can be selected:

```bash
./tools/build/build.sh --board=esp32c6-zigbee
```

Both options build ESP32-C6 firmware with Zigbee support.

### Purpose of Additional Files

- `features/zigbee/partitions-4MiB-uvoxio-zigbee.csv` — partition table for a Zigbee build;
- `features/zigbee/sdkconfig.uvosio-zigbee` — selects the custom partition table;
- `features/zigbee/sdkconfig.uzigbee` — ESP-IDF settings for Zigbee and IEEE 802.15.4.

`mpconfigboard.cmake` selects the sdkconfig defaults using the `UVOXIO_ENABLE_ZIGBEE` environment variable. A standard build uses `sdkconfig.uvosio`; a Zigbee build uses `sdkconfig.uvosio-zigbee` and `sdkconfig.uzigbee`.

Do not move partition-table settings from `sdkconfig.uvosio-zigbee` to `sdkconfig.uzigbee`: Flash layout and Zigbee stack settings are kept separate.

### Zigbee Profile Flash Layout

The Zigbee profile uses the following partitions:

| Partition    | Type | Subtype |    Address |       Size |
|--------------|------|---------|-----------:|-----------:|
| `nvs`        | data | nvs     |   `0x9000` |   `0x6000` |
| `phy_init`   | data | phy     |   `0xF000` |   `0x1000` |
| `factory`    | app  | factory |  `0x10000` | `0x2A0000` |
| `romfs`      | data | `0x8f`  | `0x2B0000` | `0x020000` |
| `vfs`        | data | fat     | `0x2D0000` | `0x12B000` |
| `zb_storage` | data | fat     | `0x3FB000` | `0x004000` |
| `zb_fct`     | data | fat     | `0x3FF000` | `0x001000` |

Flash capacity is `0x400000` (4 MiB). The `zb_storage` and `zb_fct` partitions are reserved for the Zigbee stack. Preserve their locations and sizes when modifying the table; do not use these regions for VFS, ROMFS, or user files.

In the Zigbee profile, VFS is explicitly defined in the CSV. This differs from the standard ESP32-C6 configuration, where the provided CSV table does not contain a separate VFS entry.

## Verified Configuration and Results

The following combination has been verified on the WeAct Studio ESP32-C6 Mini:

- MicroPython v1.29.0;
- ESP-IDF v5.5.2;
- uZigbee 3.4.0;
- ESP32-C6, 4 MiB Flash.

The following have been confirmed on the physical device:

- Zigbee coordinator startup;
- pairing of a Tuya ZG-227Z sensor;
- discovery of endpoint `1` and the `temperature` and `humidity` features;
- temperature readings through cluster `0x0402`, attribute `0x0000`;
- humidity readings through cluster `0x0405`, attribute `0x0000`;
- battery percentage and voltage readings through cluster `0x0001`, attributes `0x0021` and `0x0020`;
- network operation after a complete coordinator power cycle;
- automatic sensor rejoining if the sensor was powered off during coordinator startup and powered on later;
- VFS detection and mounting after flashing Zigbee firmware.

The verified Zigbee VFS layout is:

- address: `0x2D0000`;
- size: `0x12B000` (1,224,704 bytes).

The partition can be detected on the device with:

```python
import esp32

vfs_partition = esp32.Partition.find(
    esp32.Partition.TYPE_DATA,
    label="vfs"
)
print(vfs_partition)
```

Mounting showed both filesystems:

```text
[(<VfsRom>, '/rom'), (<VfsLfs2>, '/')]
```

These results confirm network recovery and rejoining for the tested ZG-227Z. They do not establish the behavior of all Zigbee devices or all failure scenarios.

The coordinator test script prints events and attributes, but it does not implement application-level persistence of the device list or user metadata. Network-state persistence by the Zigbee stack must be distinguished from the Uvoxio application device registry.

## board.env Parameters

`board.env` defines board and Flash-layout parameters, including:

- board and MicroPython target identifiers;
- physical Flash capacity;
- path to the CSV partition table;
- firmware, ROMFS, and VFS addresses and sizes;
- VFS filesystem type and geometry;
- name of the generated ROMFS image;
- parameters for additional board features.

For each new board, values must be verified against the actual module, ESP-IDF configuration, and filesystem requirements. Addresses and partition sizes must not be copied from another board without verification.

## Adding a New Board

General procedure:

1. Verify support for the target chip in the MicroPython and ESP-IDF source versions in use.
2. Create `firmware/boards/<board-id>/`.
3. Prepare `board.env`.
4. Prepare `mpconfigboard.cmake` and `mpconfigboard.h` based on a suitable MicroPython board configuration.
5. Create a CSV partition table and align it with the `board.env` parameters.
6. Build using `--board=<board-id>`.
7. Flash a physical device and verify boot, filesystems, and resource availability.

Successful compilation alone does not confirm board compatibility. Testing on the physical device is required.

## Build Isolation

Uvoxio intermediate artifacts are stored in `build/<board-id>/`. MicroPython uses its own build directory, whose name is based on `MICROPY_BOARD`.

If multiple Uvoxio configurations use the same `MICROPY_BOARD`, they may share a MicroPython build directory. Such configurations should not be built in parallel without additional isolation.

The complete build procedure is described in [BUILD.md](../BUILD.md).
