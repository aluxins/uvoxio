include(boards/mpconfigboard_esp32s2_common.cmake)

list(APPEND SDKCONFIG_DEFAULTS
    boards/ESP32_GENERIC_S2/sdkconfig.uvosio
)
