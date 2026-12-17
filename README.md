# Uvoxio Framework

<div align="center">
  <p>
    <img src="docs/assets/uvoxio-logo.png" alt="Uvoxio Framework" width="850">
  </p>
  <p><strong>
    A lightweight asynchronous framework for developing reliable embedded applications with MicroPython.
  </strong></p>
<p align="center">
  <img src="https://img.shields.io/badge/MicroPython-1.29.0-2B5797?style=for-the-badge" alt="MicroPython 1.29.0">
  <img src="https://img.shields.io/badge/ESP--IDF-5.5.2-E7352C?style=for-the-badge" alt="ESP-IDF 5.5.2">
  <img src="https://img.shields.io/badge/Platform-ESP32-E0E0E0?style=for-the-badge" alt="ESP32">
</p>
<p align="center">
  <img src="https://img.shields.io/badge/Optional%20Integration-Zigbee%203.0-4A9B70?style=flat-square" alt="Optional Zigbee 3.0">
  <sub>Enabled at build time</sub>
</p>
</div>

---

## Overview

**Uvoxio** is a service-based framework for developing embedded systems with MicroPython. Device functionality is divided into independent services, while a central coordinator manages their lifecycle and interaction.

Main capabilities and design principles:

- asynchronous task execution;
- service-based architecture and a unified `Service` interface;
- `Supervisor` for service registration, startup, monitoring, and restart;
- `EventBus` for event exchange;
- dependency and RAM usage monitoring;
- execution profiling;
- optional Wi-Fi, MQTT, HTTP, sensor, and other device services.

For details, see [Architecture](docs/architecture.md) and [Supervisor](docs/supervisor.md).

## Architecture at a Glance

Services do not call one another directly. They publish events to a shared bus, while **Service App** acts as the coordinator: it receives events and invokes the required service methods.

```text
                 ┌──────────────┐
                 │  Supervisor  │
                 └──────┬───────┘
                        │
        ┌───────────────┼───────────────┐
        │               │               │
  ┌─────▼─────┐   ┌─────▼─────┐   ┌─────▼─────┐
  │   Wi-Fi   │   │   MQTT    │   │    WEB    │
  └─────┬─────┘   └─────┬─────┘   └─────┬─────┘
        │               │               │
        └───────────────┼───────────────┘
                        │
                 ┌──────▼───────┐
                 │   EventBus   │
                 └──────┬───────┘
                        │
                 ┌──────▼───────┐
                 │ Service App  │
                 └──────────────┘
```

Each service receives four system components through the `Service` base class:

| Property        | Component       | Purpose                             |
|-----------------|-----------------|-------------------------------------|
| `self.bus`      | EventQueue      | Event exchange with the coordinator |
| `self.config`   | Config          | Static service configuration        |
| `self.settings` | SecureConfig    | Persistent user settings            |
| `self.params`   | ParameterBuffer | Dynamic parameters and device state |

For details, see [Configuration and System Components](docs/configuration.md) and [Data Storage](docs/storage.md).

## Quick Start

Building Uvoxio firmware requires a prepared Linux environment with MicroPython and ESP-IDF. Complete instructions for installing dependencies, obtaining source code, configuring ESP-IDF, and building the firmware are provided in [BUILD.md](BUILD.md).

After preparing the environment, run the following commands from the repository root:

```bash
# Development build
./tools/build/build.sh --board=esp32c6 --mode=development

# Production build
./tools/build/build.sh --board=esp32c6 --mode=production
```

If `--mode` is omitted, `development` is used.

The resulting release is placed in `build/release/`. It contains firmware and filesystem images, the Flash map, build information, flashing instructions, and checksums.

Before flashing a device, use the addresses in `README.txt` and `FLASH_MAP.csv` from the corresponding release. Do not mix files from different releases or build modes.

### Running on Standard MicroPython Firmware

Uvoxio can also be used without custom firmware. In this case, the framework and application packages are placed in the device filesystem under `lib/`:

```text
/
├── boot.py
├── main.py
└── lib/
    ├── uvoxio/
    │   ├── __init__.py
    │   ├── core/
    │   └── ...
    └── example_app/
        ├── __init__.py
        ├── app/
        └── ...
```

`boot.py` and `main.py` are taken from `firmware/vfs/`, while the `uvoxio` and `example_app` directories are taken from `packages/`.

Minimal `main.py`:

```python
import asyncio

from example_app.main import main

asyncio.run(main())
```

With this launch method, static web assets must be stored in the device filesystem. In Uvoxio firmware builds, they are placed in a separate ROMFS partition. See [Running on MicroPython](docs/development.md) and [Web Assets](docs/services/web.md).

## Main Subsystems

**Supervisor** — service lifecycle management, dependency resolution, task monitoring, resource management, execution profiles, and automatic recovery. [Details](docs/supervisor.md).

**Service Architecture** — modular asynchronous services with independent responsibilities and coordinated interaction through a common application layer. [Details](docs/service.md).

**EventBus** — event-driven communication between services and application components, reducing direct dependencies between modules. [Details](docs/architecture.md).

**MQTT** — asynchronous MQTT client with prioritized message queues, RAM buffering, and persistent Flash storage for reliable message delivery. [Details](docs/services/mqtt.md).

**Zigbee (Optional)** — Zigbee Coordinator integration, device discovery and management, network joining control, and sensor data processing. Enabled at build time. [Details](docs/services/zigbee.md).

**Web & Connectivity** — Wi-Fi connection management and asynchronous HTTP server for device configuration, monitoring, and control through a web interface. [Details](docs/services/web.md).

**Drivers** — hardware drivers isolated from services and application logic, providing interface to peripheral devices. [Details](docs/drivers.md).

**Data Storage** — separation of static configuration, persistent settings, and runtime parameters, with support for reliable data persistence. [Details](docs/storage.md).

## System Profiles

Uvoxio supports startup profiles that adapt the set and configuration of services to different device operating modes.

A profile defines:
- the services to be registered and started;
- individual service configuration parameters;
- the functionality available in a particular operating mode.

The profile is selected through `Supervisor` and stored persistently. After reboot, the device automatically starts with the selected profile.

### Built-in Profiles

| Profile         | Purpose                                     | Active services                              |
|-----------------|---------------------------------------------|----------------------------------------------|
| `configuration` | Initial device and network setup            | WiFi, Web, MQTT, Blinky, NTP, Button, APP    |
| `normal`        | Normal device operation                     | WiFi, Zigbee, MQTT, Blinky, NTP, Button, APP |
| `maintenance`   | Device maintenance and remote configuration | WiFi, Web, MQTT, Blinky, NTP, Button, APP    |

**Configuration**

Initial setup mode. Wi-Fi operates as an always-on access point, and the Web interface is available for device configuration. Zigbee is disabled.

**Normal**

Main operating mode. Zigbee is enabled for communication with wireless devices and sensors. The Web service is disabled, and Wi-Fi operates without access-point mode.

**Maintenance**

Maintenance mode. The Web interface and MQTT are available. The Wi-Fi access point starts during device startup according to the Wi-Fi service settings. Zigbee is disabled.

### Switching Profiles

Profiles can be changed in several ways:
- through the Web interface;
- using the physical device button;
- through an MQTT message.

All methods use the same `Supervisor` profile-switching mechanism. After a new profile is selected, the device stores it and reboots, starting only the required services.

### Profile Configuration

Profiles are defined in the Uvoxio system configuration. Each profile specifies a list of active services and, when required, individual service configuration overrides.

This makes it possible to create custom operating modes without modifying the service implementations.

For details, see [Supervisor](docs/supervisor.md).

## Example Application

The `uvoxio/packages/example_app/` directory contains an example business application. It combines device services into a unified operating scenario: managing system profiles, processing events, connecting Wi-Fi and MQTT workflows, forwarding Zigbee data, exposing device-state parameters, and coordinating user actions through a button and Web interface.

For details, see [Example Application](packages/example_app/README.md).

## Repository Structure

```text
uvoxio/
├── build/                  # Third-party sources and build artifacts
├── docs/                   # Project documentation
├── firmware/
│   ├── boards/             # Target board configurations
│   ├── common/             # Shared settings and frozen-module manifest
│   └── vfs/                # boot.py and main.py
├── packages/
│   ├── uvoxio/             # Framework packages
│   └── example_app/        # Example application and web assets
└── tools/
    ├── env/                # Development environment setup
    └── build/              # Build scripts
```

The `build/` directory contains third-party sources and generated artifacts. The only copies of project source files should be kept outside this directory.

## Documentation

| Document                                              | Contents                                                                      |
|-------------------------------------------------------|-------------------------------------------------------------------------------|
| [BUILD.md](BUILD.md)                                  | Environment setup, board configuration, firmware build, and release packaging |
| [Architecture](docs/architecture.md)                  | Service model, EventBus, and Service App                                      |
| [Configuration](docs/configuration.md)                | Service base class and system components                                      |
| [Data Storage](docs/storage.md)                       | Config, SecureConfig, ParameterBuffer, and Flash                              |
| [MQTT](docs/services/mqtt.md)                         | Priority queues, RAM, and FlashJournal                                        |
| [Web](docs/services/web.md)                           | HTTP server, static assets, and HTML deployment                               |
| [Zigbee](docs/services/zigbee.md)                     | Zigbee coordinator service                                                    |
| [Service](docs/service.md)                            | Base Service class                                                            |
| [Drivers](docs/drivers.md)                            | Data flow from hardware to application                                        |
| [Supervisor](docs/supervisor.md)                      | Service lifecycle and monitoring                                              |
| [Boards](docs/boards.md)                              | Target board configuration structure                                          |
| [Deployment](docs/development.md)                     | Running on standard MicroPython firmware                                      |
| [Example Application](packages/example_app/README.md) | Example business application                                                  |

## License

The project is distributed under the MIT License.
