Uvoxio + uZigbee integration overlay
====================================

Build with Zigbee using the feature flag:

    ./tools/build/build.sh --board=esp32c6 --mode=production --zigbee
   
or using the derived board profile:
     
    ./tools/build/build.sh --board=esp32c6-zigbee --mode=production

The first Zigbee build modifies two files in the local MicroPython checkout:
- ports/esp32/esp32_common.cmake
- ports/esp32/main/idf_component.yml

The changes are narrow and idempotent. The script does not overwrite complete
MicroPython vendor files. On a subsequent non-Zigbee build, it removes only
the IDF dependency block that it previously inserted. The guarded CMake
feature additions remain in place and are inactive when CONFIG_ZB_ENABLED
is disabled.

Build variants use separate MicroPython build directories:
- build-ESP32_GENERIC_C6-uvoxio
- build-ESP32_GENERIC_C6-uvoxio-zigbee

IMPORTANT FLASH LAYOUT CHANGE
-----------------------------
The ordinary ESP32-C6 profile keeps its existing flash layout.
The Zigbee profile uses a separate partition table and reduces the raw VFS
from 0x1E0000 (1.875 MiB) to 0x12B000 (about 1.17 MiB), making room for the
larger app partition and ZBOSS storage partitions.
