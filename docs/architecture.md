# Uvoxio Architecture

Uvoxio uses a service-based architecture in which each functional device module is implemented as a separate service. Services run asynchronously and interact through shared system mechanisms.

## Main Components

- **Supervisor** — registers and starts services, manages their lifecycle, and maintains the service registry.
- **Services** — independent functional modules such as Wi-Fi, MQTT, HTTP, sensors, and other components.
- **EventBus** — shared event bus.
- **Service App** — business-logic coordinator that receives events and invokes the required service methods.

```text
                 Supervisor
                      |
          +-----------+-----------+
          |           |           |
       Service     Service     Service
        Wi-Fi       MQTT        HTTP
          |           |           |
          +-----------+-----------+
                      |
                   EventBus
                      |
                  Service App
```

## Interaction Model

Services do not call one another directly. A producer service publishes an event to the bus, and the application coordinator receives it and decides which actions to perform.

```text
Producer → EventBus → Service App → Service methods
```

As a result, individual services do not need to know about the internal implementation of other services. This reduces coupling and allows components to be replaced or developed independently.

## Data Flow

A typical data path from hardware to application logic is:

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
       /   |    \
     MQTT HTTP  ...
```

The driver handles hardware communication, the service encapsulates device functionality and publishes events, and the application coordinates further processing.
