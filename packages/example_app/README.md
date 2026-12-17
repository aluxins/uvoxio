# Example Application — Uvoxio

An example business application for the **Uvoxio** framework. The application combines device services into a unified operating scenario: it manages system profiles, processes events, coordinates Wi-Fi and MQTT, forwards Zigbee data, exposes device-state parameters, and coordinates user actions through a button and the Web interface.

The main business logic is implemented in `app/app_service.py` (`APPService`). The `app/config.py` file defines profiles and service configuration, `main.py` assembles the system and starts Supervisor, and `web/` contains HTTP routes and the user interface.

## Role of APPService

`APPService` is the application's coordinating service. It does not implement low-level Wi-Fi, MQTT, Zigbee, web-server, or button functionality. Instead, it obtains references to the corresponding services, responds to system-bus events, and combines their operations into the application's overall logic.

The service declares:

- **mandatory dependencies** — `WiFiService` and `BlinkyService`;
- **optional dependencies** — `WebService`, `MQTTService`, `NtpService`, `ButtonService`, and `ZigbeeService`;
- `COORDINATOR = True` — indicates the service's coordinating role;
- `SLEEP = 10` — interval used by the base service loop.

The actual set of available services is determined by the selected system profile. Therefore, `APPService` checks whether optional services are available before using them. For example, MQTT publishing is unavailable without `MQTTService`, and Zigbee processing is unavailable without `ZigbeeService`.

### Initialization

In `initialize()`, the application obtains registered service instances through `self.service(...)`. If the Zigbee service is available, it also creates message structures for reading Zigbee attributes and initializes Zigbee parameters.

At startup, `parameter_init()` registers common parameters and handlers in `ParameterBuffer`:

| Parameter         | Purpose                                |
|-------------------|----------------------------------------|
| `IP-address`      | Current device IP address              |
| `Version`         | Application version from configuration |
| `Platform`        | MicroPython platform                   |
| `Chip Frequency`  | CPU frequency                          |
| `WiFi connection` | Wi-Fi connection state                 |
| `WiFi rssi`       | Wi-Fi signal strength                  |
| `WiFi scan`       | Network scanning handler               |
| `WiFi connect`    | Network connection handler             |
| `MQTT connection` | MQTT broker connection state           |
| `Profiler report` | Most recently prepared profiler report |

When Zigbee is available, `Zigbee Signal` and `Zigbee Devices` are also registered. These handlers provide diagnostic information and the Zigbee device list, which are also used by the Web interface.

Through `check_initialize()`, the application performs a deferred check of the basic `Version` and `Platform` parameters, resets the profiler, and marks the check as completed. It is called from the main loop after the `APPService.check` delay has elapsed.

## Main Loop and Event Handling

The `step()` method performs the application's main coordination. On each iteration, it:

1. Runs deferred initialization checks when required.
2. Retrieves one event from the system bus and passes it to `_handle_event()`.
3. Checks the Zigbee attribute queue and processes a new value.
4. Publishes an MQTT ping when the configured interval expires.

`_handle_event()` dispatches events to their handlers. In the current example, the application responds to the following event groups:

- Web interface password changes;
- Wi-Fi connection, RSSI changes, and IP address assignment;
- incoming MQTT messages and MQTT connection-state changes;
- MQTT publish acknowledgements;
- requests to apply settings;
- Zigbee device additions (currently, the event is only written to the log);
- system profile-switch requests;
- button presses.

This approach separates the event source from the resulting action. For example, a Web route does not switch the profile itself: it publishes a request to the bus, and `APPService` forwards it to Supervisor.

## System Profiles

Profiles are defined in the `System` section of `app/config.py`. Supervisor uses them to determine which services should be started. Services that are not included in a profile are not instantiated.

| Profile         | Purpose and composition                                                                                                                               |
|-----------------|-------------------------------------------------------------------------------------------------------------------------------------------------------|
| `configuration` | Initial setup mode. Starts Wi-Fi, Web, MQTT, indicators, NTP, button, and the application. Wi-Fi uses always-on access-point mode (`AP_MODE_ALWAYS`). |
| `normal`        | Main operating mode. Starts Wi-Fi, Zigbee, MQTT, indicators, NTP, button, and the application. Web is disabled; Wi-Fi uses `AP_MODE_DISABLED`.        |
| `maintenance`   | Maintenance mode. Starts Wi-Fi, Web, MQTT, indicators, NTP, button, and the application. Wi-Fi uses access-point-on-startup mode (`AP_MODE_STARTUP`). |

The default profile is `configuration`. Its storage key is `SYSTEM_PROFILE`.

The application can request a profile change in three ways:

- through the Web interface;
- through the MQTT `configure` command;
- through the physical button.

In all cases, the request is passed to Supervisor through `request_profile()`. `APPService` does not manage service lifecycles directly.

### Button Control

Press duration is processed by `_handle_button()`:

- short press — enable Zigbee device joining, if the Zigbee service is available;
- press duration between `button_switch_ms` and `button_configuration_ms` — toggle between `normal` and `maintenance`;
- press duration equal to or greater than `button_configuration_ms` — request the `configuration` profile.

Default thresholds are 3000 ms for switching between operating and maintenance profiles and 10000 ms for entering configuration mode. If the target profile is already active, the request is not sent again.

## Wi-Fi and Indicators

`wifi_scan_handler()` checks whether the Wi-Fi service is ready, performs a scan, and returns a sorted list of network names as strings.

`wifi_connect_handler(ssid, password)` connects to the specified network. If the connection succeeds, the SSID and password are stored in `settings`. If the connection fails, the handler calls `connect()` without arguments to return to the previously configured connection and returns `False`.

The `EVT_WIFI_CONNECT` event is handled by `_handle_wifi_connection()`:

- the connection state is stored in `ParameterBuffer`;
- the network state is passed to the MQTT service through `network_status()`;
- on connection, the `wifi_connect` indicator pattern is enabled and `wifi_at_mode` is disabled;
- on disconnection, the indicator patterns are switched in the opposite direction;
- the NTP service is resumed when connected and paused when the network is lost.

This allows the application to coordinate dependent service behavior with Wi-Fi availability.

## MQTT Interaction

MQTT is used to exchange data with the server and remotely control the device.

### Publishing

The `mqtt_push(topic, data, retain=False, qos=1)` method creates a message containing a timestamp and data:

```json
{
  "timestamp": 0,
  "data": {}
}
```

The actual publish topic has the form `Uvoxio_<DEVICE_ID>/<topic>`. The device identifier is obtained from `_device_id`, which in this example is a unique board/SoC identifier. The message is passed to the MQTT service through `push()`.

If the MQTT service is unavailable, the method returns `False`. The timestamp is generated by `unix_time()`, which converts MicroPython time to Unix time.

### Periodic Ping

Every `PING_INTERVAL` seconds (60 seconds by default), `_publish_ping()` publishes a message to `Uvoxio_<DEVICE_ID>/ping`. The `data` field contains device-state parameters obtained from the `health` report. If the Zigbee service is available, the number of connected Zigbee devices is also included.

After publishing, the application updates the `Profiler report` parameter with profiler data and stores the time of the last transmission.

### Incoming Commands

The MQTT service configuration defines subscriptions to the following topics:

- `Uvoxio_<DEVICE_ID>/configure` with QoS 1;
- `Uvoxio_<DEVICE_ID>/ping` with QoS 0.

The current `APPService` processes the `Uvoxio_<DEVICE_ID>/configure` topic. Broker-retained messages are ignored to prevent old commands from being executed after a connection is established.

Supported commands:

```json
{"profile": "maintenance"}
```

Requests one of the `configuration`, `normal`, or `maintenance` profiles.

```json
{"zigbee_join": 10}
```

Enables Zigbee device joining for the specified number of seconds. If no value is passed to `enable_join()`, the default duration is 255 seconds.

Incoming messages are also written to the log after processing.

### Updating MQTT Settings

The `EVT_SET_SETTINGS` event passes a settings dictionary to `_handle_settings()`. The application stores the supported MQTT parameters (`mqtt_server`, `mqtt_port`, `mqtt_password`, `mqtt_username`, `mqtt_keepalive`). If at least one value is updated successfully, `reload_config()` is called to apply the new MQTT service configuration.

## Zigbee

If `ZigbeeService` is enabled in the current profile, `APPService` creates an attribute-message object and registers parameters for retrieving signal information and the connected-device list.

During the main loop, `_handle_zigbee()` checks whether the Zigbee service is ready and retrieves a new message from `queue_attribute_cb`. The publication payload includes the following fields:

| Field     | Contents                             |
|-----------|--------------------------------------|
| `ep`      | Endpoint that reported the attribute |
| `attr`    | Attribute identifier                 |
| `cluster` | Cluster identifier                   |
| `src`     | Source address                       |
| `value`   | Attribute value                      |

The data is sent through `mqtt_push("zigbee", data)`, i.e. to the `Uvoxio_<DEVICE_ID>/zigbee` topic.

Device joining can be enabled by a short button press or by the MQTT `zigbee_join` command. The example's initial Zigbee parameters enable automatic joining permission and automatic device discovery.

## Web Interface

The Web interface connects to the application through `Routes` and `ParameterBuffer`. Routes do not access internal service objects directly; they receive the required values and handlers through application parameters.

The Web service is enabled in the `configuration` and `maintenance` profiles. It is not included in `normal`. Routes are loaded in `main.py` only if `WebService` is enabled in the active profile.

Available pages and actions:

| Route             | Purpose                                                       |
|-------------------|---------------------------------------------------------------|
| `/`               | Home page with device information and system status           |
| `/wifi`           | Scan available Wi-Fi networks and display the connection form |
| `/settings`       | View and change MQTT settings; switch the system profile      |
| `/system/profile` | Request a system profile change                               |
| `/security`       | Change the Web interface password                             |
| `/zigbee`         | View the Zigbee device list and diagnostic data               |
| `/events`         | SSE stream with current status and profiler data              |

Main pages and actions are protected by `Basic access authentication`. Static interface resources are served through separate routes. In the current code, the logo and favicon routes are registered without `auth=True`.

### Status Updates through SSE

The client opens `EventSource('/events')`. The server periodically sends two event types:

- `status` — Wi-Fi and MQTT state, RSSI, uptime, and RAM usage percentage;
- `profiler` — profiler report.

Intervals are defined in the WebService configuration. Defaults are 10 seconds for `status` and 180 seconds for `profiler`. When a new SSE connection is opened, the previous connection is closed so that only one active connection is served at a time.

### Password Changes

The security form submits the old password, the new password, and its confirmation. The route checks that the new password matches the confirmation, meets the minimum length, and that the old password is valid. The password is hashed using `hash_sha256`. If validation succeeds, the new value is stored in `SecureConfig`, and the `EVT_SECURITY_PASSWORD` event is published through the bus. `APPService` updates the password in the Web service authorization object.

## Configuration

`app/config.py` extends the base Uvoxio configuration through `deep_update(CONFIG, ...)`.

Main application settings:

| Parameter                                     | Default | Purpose                                                 |
|-----------------------------------------------|--------:|---------------------------------------------------------|
| `APPService.version`                          | `1.0.1` | Application version                                     |
| `APPService.check`                            |    `60` | Delay before initialization checks, seconds             |
| `APPService.button_switch_ms`                 |  `3000` | Button threshold for profile switching, ms              |
| `APPService.button_configuration_ms`          | `10000` | Button threshold for entering configuration profile, ms |
| `ZigbeeService.permit_join_startup`           |  `True` | Allow devices to join when ZigbeeService starts         |
| `ZigbeeService.permit_join_duration_s`        |   `255` | Initial joining-window duration, seconds                |
| `ZigbeeService.permit_join_auto_discover`     |  `True` | Enable automatic device discovery                       |
| `WebService.web_server.sse.status_interval`   |    `10` | `status` SSE event interval, seconds                    |
| `WebService.web_server.sse.profiler_interval` |   `180` | `profiler` SSE event interval, seconds                  |

GPIO assignments and indicator parameters, Wi-Fi settings for each profile, MQTT subscriptions, and custom event-bus identifiers are also defined.

Modifiable settings are stored through `SecureConfig`. In this example, the `settings` section is inherited from the base `uvoxio/config.py`. MQTT and Wi-Fi parameters can be changed through the Web interface and the MQTT settings handler.

## Application Startup

`main.py` assembles the application:

1. Runs garbage collection and prints initial memory information.
2. Creates `SecureConfig` for settings storage and `ParameterBuffer` for application parameters.
3. Creates `Supervisor`, passing configuration, settings, the parameter buffer, timeout, and debug mode.
4. Registers Uvoxio services and `APPService`.
5. If the active profile includes `WebService`, imports and passes the `Routes` class to it.
6. Starts Supervisor using `await sup.run()`.

Registering service classes does not mean that all services are instantiated on every startup. The actual set is determined by the profile selected by Supervisor.

## Application Structure

```text
example_app/
├── app/
│   ├── app_service.py   # Business logic and service coordination
│   └── config.py        # System profiles and configuration
├── web/
│   ├── routes.py        # HTTP routes and SSE
│   └── html/            # HTML, CSS, JavaScript, and graphic assets
├── drivers/             # Location for application-specific drivers
├── services/            # Location for additional application services
└── main.py              # Uvoxio initialization and Supervisor startup
```

## Responsibility Boundaries

In this architecture, `APPService` is the integration layer between infrastructure services and application behavior. Individual services are responsible for specialized operations, while the business service determines how their results and events affect device behavior.

In particular, `APPService`:

- coordinates Wi-Fi, MQTT, NTP, and indicators;
- receives application commands and forwards requests to Supervisor;
- publishes system information and Zigbee data through MQTT;
- exposes parameters and handlers to the Web interface;
- processes physical button actions.

This is an example of a Uvoxio integration application, not a complete domain-specific system. Specific security, automation, or device-control scenarios can be implemented on top of the coordination mechanisms described here.
