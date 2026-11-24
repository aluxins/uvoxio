include(boards/mpconfigboard_esp32c2_common.cmake)

set(MICROPY_SOURCE_BOARD
    ${MICROPY_BOARD_DIR}/board_init.c
)

list(APPEND SDKCONFIG_DEFAULTS
    boards/ESP32_GENERIC_C2/sdkconfig.uvosio
)
