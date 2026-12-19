include(boards/mpconfigboard_esp32h2_common.cmake)

list(APPEND SDKCONFIG_DEFAULTS
    boards/ESP32_GENERIC_H2/sdkconfig.uvosio
)
