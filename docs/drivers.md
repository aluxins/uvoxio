# Drivers

In Uvoxio, hardware drivers are separated from services and application logic.

The general model is:

```text
Drivers → Services → Core → Application
```

## Data Flow

A typical data flow from a peripheral device to application logic is:

```text
       UART / SPI / GPIO device
                  ↓
                Driver
                  ↓
                Service
                  ↓
               EventBus
                  ↓
              Service App
             /     |     \
           MQTT   HTTP   ...
```

- **Driver** communicates with a specific hardware interface or device.
- **Service** uses the driver, encapsulates its functionality, and publishes events.
- **EventBus** delivers events to the coordinator.
- **Service App** determines subsequent actions and interactions with other services.

Services must not access the drivers of other services or call neighboring services' methods directly. Application-level coordination is handled by Service App.
