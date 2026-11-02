# uvoxio 🚀

**uvoxio** (μ-Voxio) — это легковесный асинхронный микрофреймворк для создания отказоустойчивых встроенных систем на MicroPython. 

## Архитектура

- Сервисная архитектура: каждый функциональный модуль — отдельный сервис.
- Асинхронное выполнение задач.
- Supervisor для управления жизненным циклом сервисов (регистрация, запуск и реестр сервисов).
- Контроль зависимостей, перезапуск и мониторинг сервисов.
- Профилирование и контроль потребления RAM.
- EventBus для обмена событиями сервисов с координатором Service App.
- Service App — единственный координатор, который вызывает методы других сервисов.
- Остальные сервисы между собой не общаются напрямую.
- Возможность подключать различные сервисы: Wi-Fi, MQTT, HTTP, датчики и другие.

      ┌┈┈┈┈┈┈┈┈┈┈┈┈┐
      ┊ Supervisor ┊
      └┈┈┈┈┈┈┈┈┈┈┈┈┘
            │
            │  ┌┈┈┈┈┈┈┈┈┈┈┈┈┈┈┐
            ├──┊ Service Wifi ┊──┐
            ├──┊ Service MQTT ┊──┤    ┌┈┈┈┈┈┈┈┈┈┈┐
            ├──┊ Service HTTP ┊──┼─ ─→┊ EventBus ┊──┐
            ├──┊ Service ...  ┊──┤    └┈┈┈┈┈┈┈┈┈┈┘  │
            ├──┊ Service ...  ┊──┘                  │
            │  └┈┈┈┈┈┈┈┈┈┈┈┈┈┈┘                     │
            │          ↑                            │
            │          │                            │
            │  ┌┈┈┈┈┈┈┈┈┈┈┈┈┈┈┐                     │
            └──┊ Service App  ┊←─ ──────────────────┘
               └┈┈┈┈┈┈┈┈┈┈┈┈┈┈┘


## MQTT-сервис

Сервис содержит драйвер MQTTAsync и очереди сообщений двух приоритетов normal и priority.
Очередь сообщений размещается в RAM, при переполнении сообщения переносятся во Flash.
Flash очередь работает в кольцевом режиме - при переполнении более старые сообщения будут стираться.

    MQTTAsync
        │
        ▼
    MQTTQueue
        │
        ├── priority
        │      │
        │      ▼
        │  PersistentQueue
        │      ├── MQTTQueueRAM (RAM)
        │      └── FlashJournal (Flash) ─────────────────────────────────────┐
        │                                                                    │
        └── normal                                                           │
               │                                                             │
               ▼                                                             │
           PersistentQueue                                                   │
               ├── MQTTQueueRAM (RAM)                                        │
               └── FlashJournal (Flash) ──┐                                  │
                                          │                                  │
                                          │                                  │
                                          ▼                                  ▼
            ┌┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┐    ┌┄┄┄┄┄┄┄┄┄┐
            ┊ Flash      ┌────────────────┼────────────────┐       ┊    ┊ Flash   ┊
            ┊ storage    │                │                │       ┊    ┊ storage ┊
            ┊            ▼                ▼                ▼       ┊    ┊         ┊
            ┊        Segment 0        Segment 1        Segment N   ┊    └┄┄┄┄┄┄┄┄┄┘
            ┊            │                │                        ┊
            ┊            ▼                ▼                        ┊
            ┊    +----------------+ +----------------+             ┊
            ┊    | Header         | | Header         |             ┊
            ┊    | record 1       | | record 1       |             ┊
            ┊    | record 2       | | record 2       |             ┊
            ┊    | ...            | | ...            |             ┊
            ┊    +----------------+ +----------------+             ┊
            └┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┘

### Структура очередей.

- MQTTQueue отвечает только за приоритеты.
- PersistentQueue отвечает только за двухуровневое хранение.
- MQTTQueueRAM отвечает только за RAM.
- FlashJournal отвечает только за Flash.

## Драйверы

Drivers → Services → Core → Application

### Поток данных системы

                    UART device
                        ↓
                      Driver
                        ↓
                     Service
                        ↓
                     EventBus
                        ↓
                    Service App
       ┌────────────────┼────────────────┐
       ↓                ↓                ↓
    MQTT service    HTTP service        ...
    
    

## Полная структура проекта
    boot.py
    main.py
    
    config/
        secure_config.py
    
    core/
        event_bus.py
        health.py
        parameter_buffer.py
        profiler.py
        supervisor.py    
    
    lib/
        aioweb.py
        blinky.py
        ld2402.py
        mfrc522.py
        wifi_manager.py
    
    services/
        blinky_service.py
        http_service.py
        radar_service.py
        reader_service.py
        wifi_service.py
        # ota_service.py
        # mqtt_service.py
        
    web/
        html/
            ...
        basic_auth.py
        routes.py
    
    app/
        device_app.py


## Supervisor

Supervisor + Watchdog + Self-healing + Profiler
