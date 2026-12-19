# ESP32 — Uvoxio board configuration

**Статус:** подготовлена конфигурация; сборка/работоспособность на реальном устройстве не подтверждена.

Классический ESP32. Конфигурация рассчитана на стандартный вариант с Flash не менее 4 MiB. Варианты D2WD (2 MiB), UNICORE, SPIRAM/WROVER и OTA из upstream отдельно не переносились.

## Основные параметры

- MicroPython board: `ESP32_GENERIC`
- Flash profile: 4 MiB
- Bootloader/image offset: `0x1000`
- Application: `0x10000 .. 0x1fffff`
- ROMFS: `0x200000 .. 0x21ffff`
- LittleFS2 VFS: `0x220000 .. 0x3fffff`

Параметры Flash и разделов являются профилем по умолчанию для указанной ёмкости. Перед прошивкой конкретной платы необходимо сверить её Flash, кварц, PSRAM и ревизию кристалла с требованиями upstream `board.md`.
