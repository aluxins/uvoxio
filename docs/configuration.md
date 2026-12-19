# System Components and Configuration

All Uvoxio services are based on the [Service](service.md) base class, which provides a unified interface to system components.

During initialization, each service receives four main components:

| Property        | Component       | Purpose                                               |
|-----------------|-----------------|-------------------------------------------------------|
| `self.bus`      | EventQueue      | Shared event bus for interaction with the coordinator |
| `self.config`   | Config          | Static service configuration defined by the developer |
| `self.settings` | SecureConfig    | Persistent user settings stored in Flash              |
| `self.params`   | ParameterBuffer | Dynamic parameters and current runtime state in RAM   |

## Component Responsibilities

### Config

Contains service operating parameters defined at development time. These parameters determine service behavior and are not intended to be changed by the user during device operation.

### Settings

Contains persistent user-configurable device settings. They can be changed at runtime and are stored in Flash. The storage is implemented by `SecureConfig`.

### Params

Represents the runtime buffer of current device parameters. It is implemented by `ParameterBuffer`; data is held in RAM and is used to share the latest state between components.

Examples include:
- RFID card UID;
- device IP address;
- distance to an object detected by the radar;
- radar firmware version;
- current security state of the device.

### Bus

The bus provides asynchronous communication between services and the coordinator. Services publish events, and the coordinator receives and processes them.

## Usage Principles

- `config` defines how a service is expected to operate;
- `settings` contains user-modifiable device settings;
- `params` provides the current device state;
- `bus` provides event-driven communication with the coordinator.

This separation of responsibilities reduces component coupling and allows service logic and data-storage mechanisms to evolve independently.

For details on persistent and runtime storage, see [storage.md](storage.md).

## Supervisor Startup Profile

The current profile is stored in the device's encrypted settings under the `SYSTEM_PROFILE` key. Allowed values are defined in `CONFIG["System"]["profiles"]`:

- `configuration` — Wi-Fi with a configuration AP when STA is unavailable, Web, and MQTT; Zigbee is disabled.
- `normal` — Wi-Fi STA, Zigbee, and MQTT; Web and AP are disabled.
- `maintenance` — configuration AP at startup when STA is unavailable, Web, and MQTT; Zigbee is disabled.

To switch profiles from code that has access to the Supervisor instance, call `sup.request_profile("normal")`. Supervisor stores the selected profile and reboots the device.
