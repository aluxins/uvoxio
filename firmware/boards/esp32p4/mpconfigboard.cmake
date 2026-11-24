include(boards/mpconfigboard_esp32p4_common.cmake)

list(APPEND SDKCONFIG_DEFAULTS
    boards/ESP32_GENERIC_P4/sdkconfig.uvosio
)
