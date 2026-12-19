# ESP32-C6 — Uvoxio board configuration

**Статус:** сборка, прошивка и работоспособность на реальном устройстве подтверждены.

ESP32-C6.
Используется стандартная конфигурация ESP32_GENERIC_C6 для Flash 4 MiB.
Профиль рассчитан на кварц 40 MHz. Внешняя PSRAM не используется.

## Основные параметры

- MicroPython board: `ESP32_GENERIC_C6`
- Flash profile: 4 MiB
- Firmware image offset: `0x000000`
- Application: `0x010000 .. 0x1fffff`
- ROMFS: `0x200000 .. 0x21ffff`
- LittleFS2 VFS: `0x220000 .. 0x3fffff`

Параметры Flash и разделов соответствуют используемой конфигурации Uvoxio.
Сборка, прошивка и запуск проверены на WeAct Studio ESP32-C6 Mini.

Перед использованием конфигурации с другими платами ESP32-C6 необходимо
сверить фактическую ёмкость Flash, частоту кварца и аппаратную ревизию
кристалла с требованиями upstream MicroPython.

## Optional Zigbee build

ESP32-C6 supports the optional uZigbee feature. Enable it with `--zigbee` or select the `esp32c6-zigbee` profile. The Zigbee profile inherits the hardware settings but uses a separate partition table and a smaller LittleFS2 VFS to reserve space for the larger application and ZBOSS storage.
