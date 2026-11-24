# ESP32-P4 — Uvoxio board configuration

**Статус:** подготовлена конфигурация; сборка/работоспособность на реальном устройстве не подтверждена.

ESP32-P4 требует плату как минимум с 16 MiB внешней SPI Flash. Использована отдельная 16 MiB карта разделов. В базовой upstream конфигурации Wi-Fi/Bluetooth выключены; для них нужен внешний C5/C6 coprocessor variant. Ранние ревизии P4 (0.x/1.x) требуют PRE_REV3 variant — он не включён в эту базовую конфигурацию.

## Основные параметры

- MicroPython board: `ESP32_GENERIC_P4`
- Flash profile: 16 MiB
- Bootloader/image offset: `0x2000`
- Application: `0x10000 .. 0x3fffff`
- ROMFS: `0x400000 .. 0x41ffff`
- LittleFS2 VFS: `0x420000 .. 0xffffff`

Параметры Flash и разделов являются профилем по умолчанию для указанной ёмкости. Перед прошивкой конкретной платы необходимо сверить её Flash, кварц, PSRAM и ревизию кристалла с требованиями upstream `board.md`.
