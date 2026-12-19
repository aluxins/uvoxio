# uZigbee vendored source

This directory contains the uZigbee C MicroPython user module and the
`uzigbee` Python package required by the optional Uvoxio Zigbee build.

The upstream project is maintained separately. Only the files needed to build
and freeze the runtime package are vendored here; the upstream MicroPython and
ESP-IDF repositories are intentionally not included.

The C module is connected through `c_module/micropython.cmake`.
The Python package is frozen by `firmware/common/manifest.py` only when
`UVOXIO_ENABLE_ZIGBEE=1`.

See [zigbee-integration.md](../../docs/zigbee-integration.md) in the Uvoxio project for build and test
instructions.

See the [uZigbee](https://github.com/mateuszsury/uZigbee) project for more information
