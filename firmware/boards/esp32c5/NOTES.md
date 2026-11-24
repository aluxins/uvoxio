# ESP32-C5 — Uvoxio board configuration

**Статус:** подготовлена конфигурация; сборка/работоспособность на реальном устройстве не подтверждена.

ESP32-C5, стандартная конфигурация для Flash не менее 4 MiB и кварца 40/48 MHz. Сохранены upstream настройки QIO 80 MHz и CSI. Поддержка PSRAM в upstream описана как auto-detect; конкретную плату и её Flash/PSRAM нужно проверить.

## Основные параметры

- MicroPython board: `ESP32_GENERIC_C5`
- Flash profile: 4 MiB
- Bootloader/image offset: `0x2000`
- Application: `0x10000 .. 0x1fffff`
- ROMFS: `0x200000 .. 0x21ffff`
- LittleFS2 VFS: `0x220000 .. 0x3fffff`

Параметры Flash и разделов являются профилем по умолчанию для указанной ёмкости. Перед прошивкой конкретной платы необходимо сверить её Flash, кварц, PSRAM и ревизию кристалла с требованиями upstream `board.md`.
