include(boards/mpconfigboard_esp32c6_common.cmake)

list(APPEND SDKCONFIG_DEFAULTS
    boards/sdkconfig.csi
)

# Zigbee uses a separate flash map with a larger app partition and ZBOSS
# storage areas. The regular ESP32-C6 partition layout remains unchanged.
if(DEFINED ENV{UVOXIO_ENABLE_ZIGBEE} AND "$ENV{UVOXIO_ENABLE_ZIGBEE}" STREQUAL "1")
    list(APPEND SDKCONFIG_DEFAULTS
        boards/ESP32_GENERIC_C6/sdkconfig.uvosio-zigbee
        boards/ESP32_GENERIC_C6/sdkconfig.uzigbee
    )
else()
    list(APPEND SDKCONFIG_DEFAULTS
        boards/ESP32_GENERIC_C6/sdkconfig.uvosio
    )
endif()
