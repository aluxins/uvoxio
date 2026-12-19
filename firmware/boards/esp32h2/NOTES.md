# ESP32-H2 — Uvoxio board configuration

**Статус:** подготовлена конфигурация; сборка/работоспособность на реальном устройстве не подтверждена.

ESP32-H2. В чипе нет Wi-Fi; upstream отключает WLAN и ESP-NOW. Zigbee/Thread относятся к радиовозможностям H2, но их наличие в MicroPython/uZigbee нужно оценивать отдельно.

## Основные параметры

- MicroPython board: `ESP32_GENERIC_H2`
- Flash profile: 4 MiB
- Bootloader/image offset: `0x0`
- Application: `0x10000 .. 0x1fffff`
- ROMFS: `0x200000 .. 0x21ffff`
- LittleFS2 VFS: `0x220000 .. 0x3fffff`

Параметры Flash и разделов являются профилем по умолчанию для указанной ёмкости. Перед прошивкой конкретной платы необходимо сверить её Flash, кварц, PSRAM и ревизию кристалла с требованиями upstream `board.md`.
