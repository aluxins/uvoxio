# Building Uvoxio Firmware

*This document describes how to prepare a Linux build environment, build Uvoxio firmware for different ESP32-family boards, create filesystem images, and package a release.*

The examples are based on the **ESP32-C6 with 4 MiB Flash**. Two build variants are provided:

- `esp32c6` — standard Uvoxio firmware;
- `esp32c6-zigbee` or `esp32c6 --zigbee` — firmware with uZigbee/Zigbee support and a dedicated Flash layout.

The build system selects a board configuration through `--board`. Additional features can be enabled through board profiles or build options. Support for a new chip or board is added by creating a separate `firmware/boards/<board-id>/` directory.

## 1. Build Overview

A complete build is started with a single command. The default mode is `development`:

```bash
./tools/build/build.sh --board=esp32c6
```

Two build modes are supported:

```bash
# Development build
./tools/build/build.sh --board=esp32c6 --mode=development

# Production build — application starts from a frozen module
./tools/build/build.sh --board=esp32c6 --mode=production
```

If `--mode` is omitted, `development` is selected. Allowed values are `development` and `production`.

### Build Mode Differences

| Feature                           | Development               | Production                               |
|-----------------------------------|---------------------------|------------------------------------------|
| VFS `/boot.py`                    | Included                  | Not included                             |
| VFS `/main.py`                    | Included                  | Not included                             |
| Application entry point           | VFS `main.py`             | Frozen `uvoxio_start.py`                 |
| MicroPython `main.c` modification | Not required              | Patch applied automatically during build |
| Restore original `main.c`         | —                         | After build                              |
| Intended use                      | Development and debugging | Operational firmware                     |

In production mode, `uvoxio_start.py` starts the application from a frozen module. The `prepare_micropython.py` script automatically switches the entry point in `ports/esp32/main.c` to this module. Manual editing of MicroPython sources is not required; the original `main.c` is restored after the build stage.

Production removes the mutable VFS `/main.py` from the standard startup sequence, but this alone does not provide full protection against physical access to the device or access to the MicroPython REPL.

The `--board` value is the Uvoxio configuration identifier, i.e. the directory name under `firmware/boards/`. It does not have to match the MicroPython board name.

The build system performs the following stages:

1. Loads the shared development environment, build mode, and board configuration.
2. Copies board configuration files into the MicroPython source tree.
3. Prepares the VFS contents according to the build mode.
4. Creates the LittleFS2 image.
5. Creates the ROMFS image.
6. Prepares the MicroPython entry point and builds firmware with frozen modules.
7. Validates artifacts and packages the release.

Intermediate files for different configurations are isolated under `build/<board-id>/`. MicroPython and ESP-IDF sources and development tools remain shared.

## 2. Target Platform and Release Contents

The currently verified configuration is:

- microcontroller: ESP32-C6;
- Flash: 4 MiB;
- MicroPython: v1.29.0 (local source modifications may be reported as `v1.29.0-dirty`);
- ESP-IDF: v5.5.2;
- VFS: LittleFS2;
- static application assets: ROMFS.

A release contains:

| File                  | Purpose                                                                                                |
|-----------------------|--------------------------------------------------------------------------------------------------------|
| `firmware.bin`        | Merged ESP-IDF image: bootloader, partition table, MicroPython, and frozen modules                     |
| `partition-table.bin` | Separate binary copy of the partition table for verification                                           |
| `romfs.bin`           | Static application assets                                                                              |
| `vfs.bin`             | LittleFS2 image. In development it contains `boot.py` and `main.py`; in production it contains neither |
| `FLASH_MAP.csv`       | Addresses and sizes of files and partitions                                                            |
| `BUILD_INFO.txt`      | Build parameters and metadata                                                                          |
| `README.txt`          | Flashing instructions for the target board                                                             |
| `SHA256SUMS`          | Checksums of release files                                                                             |

`firmware.bin` is an ESP-IDF merged image. It already contains the bootloader, partition table, and application. Therefore, a separate write of `partition-table.bin` is not required for a normal full flash operation. This file is included in the release for verification and diagnostics.

## 3. Project Structure

Main directories:

```text
uvoxio/
├── build/
│   ├── esp-idf-tools/             # ESP-IDF tools and Python environment
│   ├── third_party/
│   │   ├── micropython/           # MicroPython sources
│   │   └── esp-idf/               # ESP-IDF sources
│   ├── <board-id>/                # Intermediate artifacts for a board
│   │   ├── vfs/
│   │   ├── romfs/
│   │   └── firmware/
│   └── release/                   # Packaged releases
├── firmware/
│   ├── boards/
│   │   └── <board-id>/            # Board-specific configuration
│   │       ├── board.env
│   │       ├── mpconfigboard.cmake
│   │       ├── mpconfigboard.h
│   │       ├── sdkconfig.uvosio   # If required
│   │       ├── partitions-*.csv
│   │       └── features/          # Additional board profiles/features
│   │           └── zigbee/        # uZigbee configuration for ESP32-C6
│   ├── common/
│   │   └── manifest.py            # MicroPython frozen modules
│   └── vfs/
│       ├── boot.py
│       └── main.py
├── packages/
│   ├── uvoxio/                    # Framework packages
│   └── example_app/
│       └── web/html/              # Source web assets for ROMFS
└── tools/
    ├── env/
    │   └── linux.sh               # Shared development environment
    └── build/
        ├── build.sh               # Main entry point
        ├── load_board.sh          # Load and validate board.env
        ├── prepare_board.sh
        ├── prepare_vfs.py
        ├── prepare_micropython.py # Switch entry point for production
        ├── build_vfs.sh
        ├── build_romfs.sh
        ├── build_firmware.sh
        ├── package.sh
        └── vfs_image/
            ├── Makefile
            └── main.c
```

The `build/` directory contains generated files and third-party sources. Do not keep the only copies of project source files there.

## 4. Installing System Dependencies

The instructions target Debian 12, including WSL2.

```bash
sudo apt update
sudo apt install -y \
    git wget curl \
    flex bison gperf \
    cmake ninja-build ccache \
    libffi-dev libssl-dev \
    dfu-util libusb-1.0-0 \
    make gcc g++ \
    python3 python3-pip python3-venv python3-setuptools
```

Install any additional system dependencies requested by the ESP-IDF installer.

Create directories for third-party sources and tools:

```bash
cd /projects/uvoxio
mkdir -p build/third_party build/esp-idf-tools
```

## 5. Installing MicroPython

### 5.1. Obtain MicroPython Sources

Clone MicroPython v1.29.0 and its submodules:

```bash
cd /projects/uvoxio/build/third_party

git clone --branch v1.29.0 --depth 1 \
    https://github.com/micropython/micropython.git micropython

cd micropython
git submodule update --init --recursive
```

If the project uses local MicroPython modifications, apply them to this source tree. In that case, the version reported by the device and written to `BUILD_INFO.txt` may have the `-dirty` suffix.

Build `mpy-cross`:

```bash
cd /projects/uvoxio/build/third_party/micropython/mpy-cross
make -j"$(nproc)"
```

Expected path:

```text
build/third_party/micropython/mpy-cross/build/mpy-cross
```

`mpy-cross` is used to precompile Python modules when building frozen modules and ROMFS.

### 5.2. Install Python Dependencies

Activate the ESP-IDF virtual environment:

```bash
source /projects/uvoxio/build/esp-idf-tools/python_env/idf5.5_py3.11_env/bin/activate
```

Change to the MicroPython directory and install dependencies:

```bash
cd /projects/uvoxio/build/third_party/micropython
python -m pip install -r tools/mpremote/requirements.txt
```

Then build `mpy-cross` as shown above:

```bash
cd /projects/uvoxio/build/third_party/micropython/mpy-cross
make -j"$(nproc)"
```

## 6. Installing ESP-IDF

Obtain ESP-IDF v5.5.2:

```bash
cd /projects/uvoxio/build/third_party

git clone --branch v5.5.2 --depth 1 \
    https://github.com/espressif/esp-idf.git esp-idf

cd esp-idf
git submodule update --init --recursive
```

Set the installation path. It must match `IDF_TOOLS_PATH` in `tools/env/linux.sh`:

```bash
export IDF_TOOLS_PATH=/projects/uvoxio/build/esp-idf-tools
```

Alternatively, activate the shared development environment (Section 7):

```bash
cd /projects/uvoxio
source tools/env/linux.sh
```

Install tools for the target chips in use. For the current ESP32-C6 configuration:

```bash
./install.sh esp32c6
```

Multiple targets can be installed at once by separating them with commas, for example:

```bash
./install.sh esp32c6,esp32c3,esp32s3
```

## 7. Activating the Shared Development Environment

Before building, run the following command from the project root:

```bash
cd /projects/uvoxio
source tools/env/linux.sh
```

The script sets the main environment variables:

- `UVOXIO_ROOT` — project root;
- `MICROPY_DIR` — MicroPython source directory;
- `ESP_IDF_DIR` — ESP-IDF source directory;
- `IDF_TOOLS_PATH` — ESP-IDF tools directory;
- `MPY_CROSS` — path to `mpy-cross`.

It also activates the ESP-IDF environment through `export.sh`.

Verify the values:

```bash
echo "$UVOXIO_ROOT"
echo "$MICROPY_DIR"
echo "$ESP_IDF_DIR"
echo "$IDF_TOOLS_PATH"
echo "$MPY_CROSS"
```

Use `source` so that environment variables remain available in the current terminal. The environment must be activated again in each new terminal.

The main `build.sh` script activates `tools/env/linux.sh` automatically if the environment has not already been activated. Therefore, a separate `source` command is not required for a normal build, but it is useful when running individual stages manually or checking environment variables.

## 8. Board Configuration

Each board has its own directory:

```text
firmware/boards/<board-id>/
```

It contains:

- `board.env` — Uvoxio build-system parameters;
- `mpconfigboard.cmake` — MicroPython board configuration and sdkconfig inclusion;
- `mpconfigboard.h` — board parameters for MicroPython;
- `sdkconfig.uvosio` — additional ESP-IDF settings, if required;
- `partitions-xxMiB-uvoxio.csv` — CSV Flash partition table.

### 8.1. BOARD_ID and MICROPY_BOARD

These are two different identifiers:

- `BOARD_ID` — Uvoxio project configuration name, used by `--board` and in `build/<board-id>/`;
- `MICROPY_BOARD` — board target name available in the MicroPython sources under `ports/esp32/boards/`.

For the current configuration:

```bash
BOARD_ID="esp32c6"
MICROPY_BOARD="ESP32_GENERIC_C6"
```

The Uvoxio build command uses `--board=esp32c6`, while the MicroPython Makefile receives `BOARD=ESP32_GENERIC_C6`.

### 8.2. board.env Parameters

The current `firmware/boards/esp32c6/board.env` contains parameters such as:

```bash
BOARD_ID="esp32c6"
BOARD_NAME="ESP32-C6"
MICROPY_BOARD="ESP32_GENERIC_C6"

FLASH_SIZE=$((0x400000))
PARTITION_TABLE_CSV="$BOARD_DIR/partitions-4MiB-uvoxio.csv"

BOOTLOADER_OFFSET=$((0x000000))
FIRMWARE_IMAGE_OFFSET=$((0x000000))
FIRMWARE_OFFSET=$((0x010000))
PARTITION_TABLE_OFFSET=$((0x008000))
ROMFS_OFFSET=$((0x200000))
ROMFS_SIZE=$((0x020000))
VFS_OFFSET=$((0x220000))
VFS_SIZE=$((0x1E0000))

VFS_TYPE="LittleFS2"
VFS_BLOCK_SIZE=4096
VFS_BLOCK_CYCLES=100
VFS_READ_SIZE=32
VFS_PROG_SIZE=32
VFS_CACHE_SIZE=128
VFS_LOOKAHEAD_SIZE=32

ROMFS_FILENAME="example_app.romfs"
```

This is an example of the current ESP32-C6 configuration. Values must be verified when adding another board.

Main parameters:

| Variable                     | Purpose                                         |
|------------------------------|-------------------------------------------------|
| `BOARD_ID`                   | Uvoxio configuration identifier                 |
| `BOARD_NAME`                 | Human-readable target chip/board name           |
| `MICROPY_BOARD`              | MicroPython board target name                   |
| `FLASH_SIZE`                 | Total physical Flash capacity, in bytes         |
| `PARTITION_TABLE_CSV`        | Path to the CSV partition table                 |
| `BOOTLOADER_OFFSET`          | Bootloader address                              |
| `FIRMWARE_IMAGE_OFFSET`      | Address used to write the merged firmware image |
| `FIRMWARE_OFFSET`            | Application partition start address             |
| `PARTITION_TABLE_OFFSET`     | Partition table address                         |
| `ROMFS_OFFSET`, `ROMFS_SIZE` | ROMFS partition address and size                |
| `VFS_OFFSET`, `VFS_SIZE`     | VFS partition address and size                  |
| `VFS_TYPE`                   | Filesystem type                                 |
| `VFS_BLOCK_SIZE`             | LittleFS2 block size                            |
| `VFS_BLOCK_CYCLES`           | LittleFS2 wear-leveling parameter               |
| `VFS_READ_SIZE`              | Minimum LittleFS2 read size                     |
| `VFS_PROG_SIZE`              | Minimum LittleFS2 program size                  |
| `VFS_CACHE_SIZE`             | LittleFS2 cache size                            |
| `VFS_LOOKAHEAD_SIZE`         | LittleFS2 lookahead buffer size                 |
| `ROMFS_FILENAME`             | Name of the generated ROMFS image               |

`VFS_BLOCK_COUNT` is calculated automatically by the loader:

```bash
VFS_BLOCK_COUNT=$((VFS_SIZE / VFS_BLOCK_SIZE))
```

Therefore, `VFS_SIZE` must be a multiple of `VFS_BLOCK_SIZE`.

`board.env` may also define optional variables for which the loader provides defaults: `ROMFS_SOURCE` (asset source directory), `FROZEN_MANIFEST` (frozen-module manifest), and `BUILD_DIR` (intermediate build directory).

`board.env` is a Bash configuration file and is loaded using `source`. It must contain only trusted project settings, not user-supplied or external data.

### 8.3. Adding a New Board Configuration

Adding a new board involves several steps.

**Step 1. Verify chip support in MicroPython and ESP-IDF.**

Find a suitable board target in:

```text
build/third_party/micropython/ports/esp32/boards/
```

Verify that the target chip has a corresponding MicroPython configuration and common board files. For example, for ESP32-C3, `ESP32_GENERIC_C3` is the expected starting point if it is available in the MicroPython version being used.

Verify that the required target is available in ESP-IDF and install its tools through `install.sh`.

**Step 2. Create the Uvoxio board configuration directory.**

For example:

```bash
mkdir -p firmware/boards/esp32c3
```

The directory name becomes `BOARD_ID`, used in the build command:

```bash
./tools/build/build.sh --board=esp32c3
```

**Step 3. Create board.env.**

Copy `firmware/boards/esp32c6/board.env` to the new directory and update its parameters:

```text
firmware/boards/esp32c3/board.env
```

At a minimum, verify and define:

- `BOARD_ID` and `BOARD_NAME`;
- `MICROPY_BOARD`;
- `FLASH_SIZE`;
- `PARTITION_TABLE_CSV`;
- addresses and sizes of all partitions;
- VFS geometry and LittleFS2 parameters.

Do not copy ESP32-C6 addresses without verification. ESP32-C3 may have a different Flash capacity, bootloader/partition-table configuration, and module-specific limitations.

**Step 4. Prepare MicroPython board files.**

Add the following files to `firmware/boards/esp32c3/`:

```text
mpconfigboard.cmake
mpconfigboard.h
```

Create them based on the appropriate ESP32-C3 MicroPython configuration from the installed source tree. Do not mechanically copy the C6 files.

`mpconfigboard.cmake` must include the correct ESP32-C3 common configuration and required sdkconfig defaults. `mpconfigboard.h` must specify the correct board and MCU names and required MicroPython parameters.

If additional ESP-IDF settings are required, add `sdkconfig.uvosio` and include it from `mpconfigboard.cmake`.

**Step 5. Create the partition table.**

Prepare a CSV file in the board directory and set its path in `PARTITION_TABLE_CSV`.

The table must match the physical Flash capacity and the ESP-IDF/MicroPython configuration. Application, ROMFS, and VFS partitions must be consistent. Addresses and sizes in the CSV must match the values in `board.env`.

Verify:

- partition alignment according to ESP-IDF and filesystem requirements;
- no overlapping partitions;
- the end of the last partition does not exceed `FLASH_SIZE`;
- ROMFS fits in its partition;
- VFS size is a multiple of the LittleFS2 block size.

**Step 6. Validate the configuration and build.**

Run:

```bash
./tools/build/build.sh --board=esp32c3
```

The build should create a separate directory:

```text
build/esp32c3/
├── vfs/
├── romfs/
└── firmware/
```

The release is placed in `build/release/` with the `esp32c3` identifier.

**Step 7. Verify firmware on a physical device.**

Before using the release, verify:

- partition table and firmware addresses;
- successful MicroPython startup;
- VFS mounting and file availability;
- ROMFS asset access;
- operation of `boot.py` and `main.py`;
- agreement between the configured and actual Flash capacity.

The first successful build for a new board does not by itself confirm compatibility. The device must be flashed and its boot process and filesystems tested.

### 8.4.1. Additional ESP32-C6 Configuration Files

The ESP32-C6 configuration tree contains:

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

`esp32c6-zigbee/board.env` is a profile that inherits the hardware configuration from `esp32c6`. It defines `BASE_BOARD="esp32c6"` and `ENABLE_ZIGBEE=1`. This avoids duplicating board settings, the MicroPython target, and Flash parameters.

The base `esp32c6/board.env` defines Zigbee profile parameters: `ZIGBEE_SUPPORTED`, the path to the separate partition table, and ROMFS/VFS addresses and sizes for a Zigbee build.

`mpconfigboard.cmake` selects sdkconfig defaults using the `UVOXIO_ENABLE_ZIGBEE` environment variable:

- a standard build includes `sdkconfig.uvosio`;
- a Zigbee build includes `sdkconfig.uvosio-zigbee` and `sdkconfig.uzigbee`.

`sdkconfig.uvosio-zigbee` selects the custom partition table for the Zigbee profile. `sdkconfig.uzigbee` enables ESP-IDF components for Zigbee/IEEE 802.15.4 and uZigbee settings. Partition-table settings must not be moved to `sdkconfig.uzigbee`; they belong in `sdkconfig.uvosio-zigbee`.

### 8.5. Building ESP32-C6 with Zigbee

A separate uZigbee configuration is supported for ESP32-C6.

Using the dedicated profile:

```bash
./tools/build/build.sh --board=esp32c6-zigbee
```

Enabling Zigbee for the base profile:

```bash
./tools/build/build.sh --board=esp32c6 --zigbee
```

Both options select the ESP32-C6 Zigbee configuration. The `esp32c6-zigbee` profile inherits the hardware parameters from `esp32c6`, but uses a separate partition table and a smaller VFS, reserving Flash for the larger application and Zigbee stack storage areas.

The Zigbee profile uses the following layout:

| Region              |    Address |         Size |
|---------------------|-----------:|-------------:|
| Firmware image      | `0x000000` | merged image |
| Factory application | `0x010000` |   `0x2A0000` |
| ROMFS               | `0x2B0000` |   `0x020000` |
| LittleFS2 VFS       | `0x2D0000` |   `0x12B000` |
| `zb_storage`        | `0x3FB000` |   `0x004000` |
| `zb_fct`            | `0x3FF000` |   `0x001000` |

The Zigbee partition table explicitly defines `vfs`, `zb_storage`, and `zb_fct`. Do not write `romfs.bin` or `vfs.bin` to the standard ESP32-C6 addresses: the addresses differ in the Zigbee profile.

The `zb_storage` and `zb_fct` partitions are reserved for the Zigbee stack. Preserve their purpose when modifying the layout. Their presence does not imply that their contents should be modified manually.

In the standard ESP32-C6 table, VFS is not represented by a separate CSV entry. Its region starts after ROMFS and is determined by the VFS registration mechanism in the MicroPython build being used. In the Zigbee table, VFS is explicitly listed because the remaining Flash is divided between VFS and Zigbee storage areas.

Verified Zigbee configuration:

- WeAct Studio ESP32-C6 Mini;
- 4 MiB Flash;
- MicroPython v1.29.0;
- ESP-IDF v5.5.2;
- uZigbee 3.4.0;
- LittleFS2 VFS;
- ROMFS for static application assets.

### 8.6. Build Isolation

Uvoxio artifacts are stored separately:

```text
build/esp32c6/
build/esp32c3/
```

However, MicroPython builds firmware in its own directory:

```text
build/third_party/micropython/ports/esp32/build-<MICROPY_BOARD>/
```

The MicroPython build directory is therefore determined by `MICROPY_BOARD`, not `BOARD_ID`. If two Uvoxio configurations use the same `MICROPY_BOARD`, they share a MicroPython build directory and may overwrite the shared board configuration files. Such configurations must not be built in parallel without additional isolation.

## 9. Preparing VFS

The source startup files are located in:

```text
firmware/vfs/
├── boot.py
└── main.py
```

`tools/build/prepare_vfs.py` copies the startup files to the selected board's build directory:

```text
build/<board-id>/vfs/
```

The file set depends on `UVOXIO_MODE`:

- `development`: `boot.py` and `main.py` are included in VFS;
- `production`: `boot.py` and `main.py` are **not** included in VFS. They are also removed from the intermediate directory if left over from a previous build.

Then `tools/build/build_vfs.sh` runs the host-side generator from `tools/build/vfs_image/`. The generator supports both VFS layouts: in production mode, it creates a filesystem without `/boot.py` and `/main.py`.

The generator uses the LittleFS2 sources from the MicroPython tree and emulates NOR Flash in a regular file: programming can only change bits from `1` to `0`, while erasing a block fills it with `0xFF`.

LittleFS2 geometry and parameters are passed to the generator from `board.env`. Image size is `VFS_BLOCK_SIZE * VFS_BLOCK_COUNT` and must match `VFS_SIZE`.

Output:

```text
build/<board-id>/vfs/vfs.bin
```

## 10. Building ROMFS

Immutable application assets are stored, for example, in:

```text
packages/example_app/web/html/
```

This directory may contain HTML, CSS, JavaScript, SVG files, and images.

`tools/build/build_romfs.sh` uses `mpremote romfs` and `mpy-cross` to create the image. The source directory is specified by `ROMFS_SOURCE`, the image name by `ROMFS_FILENAME`, and the maximum allowed size by `ROMFS_SIZE` in the board configuration.

Output for the current application:

```text
build/<board-id>/romfs/example_app.romfs
```

The image must fit in the ROMFS partition. The script checks its actual size against `ROMFS_SIZE`.

## 11. Building MicroPython Firmware

The list of frozen Python modules is defined in:

```text
firmware/common/manifest.py
```

`tools/build/build_firmware.sh` uses `MICROPY_BOARD` from `board.env`, prepares the board configuration, and runs the MicroPython Makefile with the specified manifest.

For ESP32-C6:

```text
MICROPY_BOARD=ESP32_GENERIC_C6
```

The result is copied to:

```text
build/<board-id>/firmware/firmware.bin
```

This is an ESP-IDF merged image containing the bootloader, partition table, MicroPython, and frozen modules. A separate binary partition table is also included in the release as `partition-table.bin`.

Monitor the application size against the `factory` partition. If the application approaches the partition limit, review the frozen-module set and build settings or reconsider the Flash layout.

## 12. Complete Build

For ESP32-C6 in development mode:

```bash
cd /projects/uvoxio
./tools/build/build.sh --board=esp32c6 --mode=development
```

For a production release:

```bash
./tools/build/build.sh --board=esp32c6 --mode=production
```

If `--mode` is omitted, `development` is used:

```bash
./tools/build/build.sh --board=esp32c6
```

The board parameter can also be supplied with a space:

```bash
./tools/build/build.sh --board esp32c6
```

For another configuration, use its `BOARD_ID`, for example:

```bash
./tools/build/build.sh --board=esp32c3
```

Use the `--clean-frozen` option to rebuild all frozen modules:

```bash
./tools/build/build.sh --board=esp32c6 --clean-frozen
```

Available configurations and command help can be displayed with:

```bash
./tools/build/build.sh --help
```

The main script loads `tools/env/linux.sh` itself. Then `load_board.sh` validates and exports the selected `board.env` parameters.

To run an individual stage manually, first activate the environment and select the board and mode:

```bash
source tools/env/linux.sh
export UVOXIO_BOARD=esp32c6
export UVOXIO_MODE=development  # or production

./tools/build/prepare_vfs.py
./tools/build/build_vfs.sh
```

When running stages manually, `UVOXIO_MODE` must be set explicitly. The main `build.sh` script does this automatically.

## 13. Packaging a Release

Packaging is performed automatically at the end of `build.sh` by:

```text
tools/build/package.sh
```

The version is read from the `VERSION` file in the project root. If the file is absent, the Git version or the fallback value `dev` is used.

A separate directory is created for each build, for example:

```text
build/release/uvoxio-esp32c6-0.1.0-20261122-092648/
```

The release contains `firmware.bin`, `partition-table.bin`, `romfs.bin`, `vfs.bin`, `FLASH_MAP.csv`, `BUILD_INFO.txt`, `README.txt`, and `SHA256SUMS`.

`BUILD_INFO.txt` contains actual file sizes, MicroPython and ESP-IDF versions, board parameters, filesystem geometry, and build mode. The `Build mode` field contains `development` or `production`, for example:

```text
Version:       0.1.0
Build mode:    production
Build ID:      20261123-145300
```

`README.txt` is generated with the target board name, Flash capacity, firmware addresses, and a description of the VFS contents for the selected mode.

`package.sh` also checks basic layout constraints: merged firmware size, partition table boundaries, ROMFS size, VFS size, and partition boundaries against Flash capacity.

## 14. Flashing the Device

For a complete installation, use ESP Flash Download Tool or another compatible Flash-writing utility for the target ESP32.

The exact write addresses must be taken from `README.txt` and `FLASH_MAP.csv` in the specific release. The build mode does not change Flash partition addresses, but it changes the contents of `vfs.bin` and the application startup method.

For ESP32-C6, addresses depend on the selected profile.

**Standard `esp32c6` profile:**

| File           |    Address |
|----------------|-----------:|
| `firmware.bin` | `0x000000` |
| `romfs.bin`    | `0x200000` |
| `vfs.bin`      | `0x220000` |

**Zigbee `esp32c6-zigbee` profile:**

| File           |    Address |
|----------------|-----------:|
| `firmware.bin` | `0x000000` |
| `romfs.bin`    | `0x2B0000` |
| `vfs.bin`      | `0x2D0000` |

For a complete development or production installation, write `firmware.bin`, `romfs.bin`, and `vfs.bin` to the addresses specified in the README belonging to that release. The Zigbee profile also contains `zb_storage` and `zb_fct` partitions. They are defined in the partition table inside `firmware.bin` and are not separate image files to be written manually. For a clean installation, erasing the entire Flash first is recommended.

Do not write `partition-table.bin` separately when using the merged `firmware.bin`: the partition table is already included. Restart the device after flashing.

**Important:** do not mix artifacts from different releases or build modes. For example, do not flash a production `firmware.bin` together with a development `vfs.bin`. Use files from the same release directory. When updating only selected partitions, first verify that the remaining partitions are compatible with the firmware version.

Do not use ESP32-C6 addresses for another board. Always refer to the README inside the corresponding release directory.

## 15. Verifying a Release Package

Change to the generated release directory:

```bash
cd build/release/uvoxio-esp32c6-<version>-<build-id>
```

Verify checksums:

```bash
sha256sum -c SHA256SUMS
```

Each file should be marked `OK`.

The following additional checks are recommended:

- all files listed in the README are present;
- `Build mode` in `BUILD_INFO.txt` matches the selected build mode;
- sizes in `BUILD_INFO.txt` match the actual file sizes;
- addresses in `FLASH_MAP.csv` match the partition table;
- `romfs.bin` does not exceed the ROMFS partition size;
- `vfs.bin` matches the VFS partition size;
- development VFS contains `boot.py` and `main.py`;
- production VFS does **not** contain `boot.py` or `main.py`;
- the target module has the Flash capacity specified in the configuration.

## 16. Verifying Zigbee Firmware on ESP32-C6

The Zigbee build has been tested on a physical WeAct Studio ESP32-C6 Mini board with a Tuya ZG-227Z temperature and humidity sensor.

Verified stack configuration:

- MicroPython v1.29.0;
- ESP-IDF v5.5.2;
- uZigbee 3.4.0;
- ESP32-C6, 4 MiB Flash.

The following behavior was confirmed:

1. The coordinator starts and forms/starts a Zigbee network.
2. The ZG-227Z sensor joins the network.
3. Automatic discovery identifies the `temperature` and `humidity` features on endpoint `1`.
4. ZCL reports are received:
   - Temperature Measurement, cluster `0x0402`, attribute `0x0000`;
   - Relative Humidity, cluster `0x0405`, attribute `0x0000`;
   - Power Configuration, cluster `0x0001`, attributes `0x0021` (battery percentage) and `0x0020` (battery voltage).
5. After a complete coordinator power cycle, a previously joined sensor resumes sending data without manual pairing.
6. If the sensor is powered off while the coordinator starts and is powered on later, it rejoins the network automatically. The log shows `device_update`, `device_announce`, a device-added event, and subsequent attribute reports.
7. The VFS partition is detected through `esp32.Partition.find(esp32.Partition.TYPE_DATA, label="vfs")` and is mounted alongside ROMFS.

For the verified Zigbee layout, VFS starts at `0x2D0000` and has a size of `0x12B000` (1,224,704 bytes). Device testing detected the `vfs` partition with these parameters and mounted it successfully:

```text
[(<VfsRom>, '/rom'), (<VfsLfs2>, '/')]
```

These tests confirm network recovery and rejoining for the tested sensor. They do not replace separate testing of all recovery scenarios, such as coordinator reset, device removal from the network, or power loss during state persistence.

The coordinator test script prints events and attributes, but it does not implement an application-level device registry or store user-defined sensor metadata. Network-state persistence and application-level device descriptions must be treated as separate concerns.

## 17. Typical Release Build Workflow

After the ESP32-C6 tools have been installed, two main build modes are available.

Development:

```bash
cd /projects/uvoxio
./tools/build/build.sh --board=esp32c6 --mode=development
```

Production:

```bash
cd /projects/uvoxio
./tools/build/build.sh --board=esp32c6 --mode=production
```

Zigbee development and production:

```bash
./tools/build/build.sh --board=esp32c6-zigbee --mode=development
./tools/build/build.sh --board=esp32c6-zigbee --mode=production
```

Alternatively, use the base board with the `--zigbee` flag to enable Zigbee without a separate `BOARD_ID`.

After the build completes, list generated releases:

```bash
ls -1dt build/release/uvoxio-esp32c6-*
```

Change to the latest release directory and verify its checksums:

```bash
cd build/release/uvoxio-esp32c6-<version>-<build-id>
sha256sum -c SHA256SUMS
```

For a new board, repeat the build command with its `BOARD_ID` after creating its configuration as described in Section 8. The completed release directory can be archived and distributed for device flashing.

## 18. Production Mode

Because REPL and JTAG are enabled in the board parameter file `mpconfigboard.h`, disabling the following macros is recommended for security:

```text
#define MICROPY_HW_ENABLE_UART_REPL         (0)
#define MICROPY_HW_ESP_USB_SERIAL_JTAG      (0)
#define MICROPY_HW_USB_CDC                  (0)
```

Check whether these macros are available for each specific chip.

| Macro                            | Purpose                    |
|----------------------------------|----------------------------|
| `MICROPY_HW_ENABLE_UART_REPL`    | REPL through UART0         |
| `MICROPY_HW_USB_CDC`             | USB CDC (virtual COM port) |
| `MICROPY_HW_ESP_USB_SERIAL_JTAG` | USB Serial/JTAG            |
