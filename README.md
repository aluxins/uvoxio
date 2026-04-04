
## Архитектура
Drivers → Services → Core → Application

## Поток данных системы
    UART radar 24G
       ↓
    driver
       ↓
    radar_service
       ↓
    EventBus
       ↓
    device_app
       ↓
    # mqtt_service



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
