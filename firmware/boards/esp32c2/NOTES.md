# ESP32-C2 — Uvoxio board configuration

**Статус:** подготовлена конфигурация; сборка/работоспособность на реальном устройстве не подтверждена.

ESP32-C2, стандартный вариант для Flash не менее 4 MiB и кварца 26 MHz. Upstream FLASH_2M variant не включён. Сохранён board_init.c и startup hook из оригинальной конфигурации.

## Основные параметры

- MicroPython board: `ESP32_GENERIC_C2`
- Flash profile: 4 MiB
- Bootloader/image offset: `0x0`
- Application: `0x10000 .. 0x1fffff`
- ROMFS: `0x200000 .. 0x21ffff`
- LittleFS2 VFS: `0x220000 .. 0x3fffff`

Параметры Flash и разделов являются профилем по умолчанию для указанной ёмкости. Перед прошивкой конкретной платы необходимо сверить её Flash, кварц, PSRAM и ревизию кристалла с требованиями upstream `board.md`.
