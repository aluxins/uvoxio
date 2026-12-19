#ifndef MICROPY_HW_BOARD_NAME
#define MICROPY_HW_BOARD_NAME "Uvoxio ESP32-S3 N16R8"
#endif
#define MICROPY_HW_MCU_NAME "ESP32-S3"

// Keep UART REPL available for boards with an external USB-UART bridge.
#define MICROPY_HW_ENABLE_UART_REPL (1)

#define MICROPY_HW_I2C0_SCL (9)
#define MICROPY_HW_I2C0_SDA (8)
#define MICROPY_VFS_ROM (1)
