# ESP32-S2 — Uvoxio board configuration

**Статус:** подготовлена конфигурация; сборка/работоспособность на реальном устройстве не подтверждена.

ESP32-S2, стандартный вариант для Flash не менее 4 MiB. Bluetooth отключён, как в upstream. PSRAM поддерживается upstream с auto-detect; Octal PSRAM не является отдельным вариантом в данном каталоге.

## Основные параметры

- MicroPython board: `ESP32_GENERIC_S2`
- Flash profile: 4 MiB
- Bootloader/image offset: `0x1000`
- Application: `0x10000 .. 0x1fffff`
- ROMFS: `0x200000 .. 0x21ffff`
- LittleFS2 VFS: `0x220000 .. 0x3fffff`

Параметры Flash и разделов являются профилем по умолчанию для указанной ёмкости. Перед прошивкой конкретной платы необходимо сверить её Flash, кварц, PSRAM и ревизию кристалла с требованиями upstream `board.md`.
