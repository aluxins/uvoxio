# ESP32-C3 — Uvoxio board configuration

**Статус:** сборка, прошивка и работоспособность на реальном устройстве подтверждены.

ESP32-C3.
Используется стандартная конфигурация ESP32_GENERIC_C3 для Flash 4 MiB.
Профиль рассчитан на кварц 40 MHz. Внешняя PSRAM не используется.

## Основные параметры

- MicroPython board: `ESP32_GENERIC_C3`
- Flash profile: 4 MiB
- Firmware image offset: `0x000000`
- Application: `0x010000 .. 0x1fffff`
- ROMFS: `0x200000 .. 0x21ffff`
- LittleFS2 VFS: `0x220000 .. 0x3fffff`

Параметры Flash и разделов соответствуют используемой конфигурации Uvoxio.
Фактическая сборка и работа проверены на WeAct Studio ESP32-C3 Core Board.

Upstream MicroPython ESP32_GENERIC_C3 рассчитан на платы с Flash
не менее 4 MiB и требует ESP32-C3 revision 3 или новее для стандартного
распространяемого firmware profile. При использовании других модулей
необходимо проверить ревизию кристалла и характеристики Flash.