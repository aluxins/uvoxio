# ESP32-S3 N16R8 — Uvoxio board configuration

**Профиль:** 16 MiB Quad SPI Flash + 8 MiB Octal PSRAM.

**Статус:** конфигурация подготовлена под маркировку N16R8; сборка, прошивка и работоспособность на реальном устройстве подтверждены.

## Используемые настройки

- MicroPython board: `ESP32_GENERIC_S3`
- Flash: 16 MiB, QIO, 80 MHz (upstream `sdkconfig.flash_qio_80m`)
- PSRAM: Octal, 8 MiB (upstream variant `sdkconfig.spiram_oct`)
- CPU: 240 MHz (upstream `sdkconfig.240mhz`)
- CSI: сохранён upstream default `sdkconfig.csi`
- Bootloader/image offset: `0x000000`
- Partition table offset: `0x008000`

Для Octal PSRAM намеренно используется upstream S3 variant `spiram-oct`: обычный `ESP32_GENERIC_S3` автоматически обнаруживает стандартную PSRAM, но upstream отдельно указывает применять `spiram-oct` для Octal PSRAM.

## Карта Flash

| Раздел | Начало | Размер | Конец (не включительно) |
|---|---:|---:|---:|
| NVS | `0x009000` | `0x006000` | `0x00F000` |
| PHY init | `0x00F000` | `0x001000` | `0x010000` |
| Factory app | `0x010000` | `0x3F0000` | `0x400000` |
| ROMFS | `0x400000` | `0x020000` | `0x420000` |
| LittleFS2 VFS | `0x420000` | `0xBE0000` | `0x1000000` |

Размер VFS кратен размеру блока 4096 байт: 3040 блоков.

## Проверка на плате

После сборки и прошивки проверить:

1. Что загрузчик определяет 16 MiB Flash.
2. Что PSRAM обнаружена и доступна; ожидаемый физический объём — 8 MiB.
3. Что `gc.mem_free()` и `esp32`/`machine` diagnostics соответствуют ожидаемой конфигурации MicroPython.
4. Что ROMFS монтируется, LittleFS2 форматируется/монтируется и сохраняет файлы после перезапуска.
5. Что UART REPL и используемый USB-интерфейс платы работают.

Фактическая доступность PSRAM для MicroPython heap может быть меньше физического объёма из-за резервирования памяти системой и драйверами.
