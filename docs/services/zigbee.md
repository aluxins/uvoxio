# ZigbeeService

## Purpose

`ZigbeeService` integrates Zigbee 3.0 into Uvoxio and manages the Zigbee network coordinator through the `uZigbee` library.

The service is responsible for:

- initializing and starting the coordinator;
- forming the Zigbee network;
- managing device joining permission (Permit Join);
- discovering and registering devices;
- saving and restoring the device registry;
- receiving telemetry from Zigbee devices;
- forwarding system events and data to other Uvoxio components.

The service uses the asynchronous `Service` model and communicates with the application through `EventBus` and message queues.

## Service Configuration

The main Zigbee network parameters are passed when creating the `uzigbee.Coordinator` instance.

| Parameter                        | Default               | Purpose                                   |
|----------------------------------|-----------------------|-------------------------------------------|
| `persistence_path`               | `zigbee_devices.json` | File used to persist the device registry  |
| `network_mode`                   | `guided`              | Network formation mode                    |
| `auto_channel_scan_wifi`         | `False`               | Disables automatic Wi-Fi channel scanning |
| `auto_channel_preferred`         | `(15, 20, 25, 11)`    | Preferred Zigbee channels                 |
| `auto_channel_blacklist`         | `(26,)`               | Excluded channels                         |
| `auto_discovery`                 | `True`                | Automatic device discovery                |
| `strict_discovery`               | `False`               | Non-strict discovery mode                 |
| `discover_timeout_ms`            | `5000`                | Device discovery timeout                  |
| `discover_poll_ms`               | `200`                 | Discovery polling interval                |
| `join_debounce_ms`               | `900`                 | Join confirmation delay                   |
| `discovery_retry_max`            | `12`                  | Maximum number of discovery retries       |
| `discovery_retry_base_ms`        | `500`                 | Initial retry delay                       |
| `discovery_retry_max_backoff_ms` | `8000`                | Maximum retry delay                       |

Permit Join parameters are defined in the `ZigbeeService` configuration:

```text
"ZigbeeService": {
    "permit_join_startup": True,
    "permit_join_duration_s": 255,
    "permit_join_auto_discover": True,
}
```

| Parameter                   | Default | Purpose                                                     |
|-----------------------------|---------|-------------------------------------------------------------|
| `permit_join_startup`       | `True`  | Automatically allow devices to join when the service starts |
| `permit_join_duration_s`    | `255`   | Duration of the join window, in seconds                     |
| `permit_join_auto_discover` | `True`  | Enable automatic discovery of joining devices               |

Parameters are available through `self.config` and are read when the service instance is created.

## Initialization and Startup

`ZigbeeService` declares the following lifecycle parameters:

```text
DEPENDS = ["WiFiService"]

SLEEP = 50
STARTUP_HEAVY = True
```

`DEPENDS` defines the dependency on `WiFiService`.

`SLEEP` sets the delay between `step()` iterations.

`STARTUP_HEAVY` tells `Supervisor` that service startup places a significant load on memory. After the coordinator starts, Supervisor waits for heap usage to stabilize before continuing normal startup.

Initialization is performed in `initialize()`.

Main stages:

1. Create an instance of `uzigbee.Coordinator`.
2. Create queues for system signals and attributes.
3. Register coordinator callbacks.
4. Start the Zigbee stack and form the network.
5. Restore the saved device registry.

The coordinator is started with:

```text
self.coordinator.start(form_network=True)
```

If startup fails, `initialize()` returns `False`, allowing Supervisor to handle the failed service initialization.

The registry is restored after startup:

```text
result = self.coordinator.load_registry()
```

The registry contains information about discovered Zigbee devices and allows that information to be restored after a device reboot.

## Device Joining Control (Permit Join)

Permit Join is the Zigbee mechanism that allows new devices to join the coordinator's network.

`ZigbeeService` supports two ways to activate it:

- automatic activation when the service starts;
- calling `enable_join()` from the application.

### Automatic Activation

At the beginning of `step()`, the service checks the join-permission state and the `permit_join_startup` setting.

If automatic activation is enabled, the service calls `enable_join()`.

If the attempt fails, the next attempt is made after one second.

### enable_join() Method

```text
def enable_join(self, duration_s=None):
```

Opens a device joining window.

**Parameters:**

- `duration_s` — duration of the joining window in seconds. If omitted (`None`), the `permit_join_duration_s` configuration value is used.

**Return value:**

- `True` — the coordinator accepted the request;
- `False` — the coordinator is unavailable or the operation failed.

Implementation:

```text
def enable_join(self, duration_s=None):

    if self.coordinator is None:
        return False

    if duration_s is None:
        duration_s = self._permit_duration

    try:
        self.coordinator.permit_join(
            duration_s,
            auto_discover=self._permit_auto_discover
        )

        self._permit_open = True
        self._next_permit_try = 0

        return True

    except Exception as exc:
        self._permit_open = False

        if self.debug:
            print("Zigbee Permit Join error:", repr(exc))

        return False
```

The method is synchronous and can be called from application event handlers.

### External Control

Device joining can be controlled through different interfaces:

- MQTT;
- a physical button;
- the Web interface or other application components.

External events are handled at the application level. `APPService` receives the corresponding event and calls `ZigbeeService.enable_join()`.

This keeps Zigbee network management independent of the specific user interface.

## Device Discovery and Registry Persistence

The coordinator provides two callbacks for registry changes:

```text
self.coordinator.on_device_added(self._on_device_added)
self.coordinator.on_device_updated(self._on_device_updated)
```

### _on_device_added()

Called when a new device is added to the coordinator registry.

It receives a device object containing information exposed by the `uZigbee` API, including:

- `short_addr` — short network address;
- `ieee_addr` — unique IEEE address;
- `features` — discovered capabilities;
- `endpoints()` — list of device endpoints.

### _on_device_updated()

Called when information about an already discovered device is updated.

Both callbacks pass processing to the shared `_save_registry()` method.

### _save_registry()

The method performs two operations:

1. Saves the coordinator's current registry to persistent storage.
2. Publishes the `EVT_ZIGBEE_DEVICE_ADDED` event through `EventBus`, passing the device's short address.

```text
def _save_registry(self, device):

    self.coordinator.save_registry(force=True)

    self.bus.push(
        self.bus.EVT_ZIGBEE_DEVICE_ADDED,
        device.short_addr
    )
```

The application uses this event to retrieve the current device list or update the user interface.

In the current implementation, both callbacks publish the same event type.

## System Signal Handling

The following callback receives system events from the Zigbee stack:

```text
_signal_cb(self, signal_id, status)
```

Parameters:

| Parameter   | Purpose                          |
|-------------|----------------------------------|
| `signal_id` | System signal identifier         |
| `status`    | Operation result or event status |

The signal name is obtained using:

```text
uzigbee.signal_name(signal_id)
```

Zigbee stack signals used by the service include:

| Identifier | Signal                    | Purpose                                       |
|------------|---------------------------|-----------------------------------------------|
| `0x01`     | `skip_startup`            | Zigbee stack startup initialization completed |
| `0x02`     | `device_announce`         | Device announcement on the network            |
| `0x0B`     | `formation`               | Zigbee network formation                      |
| `0x12`     | `device_associated`       | Device joined the network                     |
| `0x17`     | `production_config_ready` | Stack configuration is ready                  |
| `0x2F`     | `device_authorized`       | Joined device authorization                   |
| `0x30`     | `device_update`           | Device information updated                    |
| `0x36`     | `permit_join_status`      | Join permission state changed                 |

The service does not implement separate business logic for each identifier. It converts the signal into a message and places it in the `queue_signal_cb` queue.

Message format:

```text
{
    "SIGNAL:": name,
    "id": int(signal_id),
    "status": int(status)
}
```

Messages can be retrieved through `get_signals_info()`.

## Receiving Device Attributes

The following callback receives telemetry:

```text
_attribute_cb(self, *event)
```

It handles read or report events for Zigbee cluster attributes.

Depending on the event format and library version, the callback supports several argument layouts:

| Argument count | Format                                                                       |
|----------------|------------------------------------------------------------------------------|
| 5              | `endpoint, cluster_id, attr_id, value, status`                               |
| 6              | `endpoint, cluster_id, attr_id, value, attr_type, status`                    |
| 7 or more      | `source_short, endpoint, cluster_id, attr_id, value, attr_type, status, ...` |

Main parameters:

| Parameter      | Purpose                            |
|----------------|------------------------------------|
| `source_short` | Short address of the source device |
| `endpoint`     | Device endpoint                    |
| `cluster_id`   | Cluster identifier                 |
| `attr_id`      | Attribute identifier               |
| `value`        | Attribute value                    |
| `attr_type`    | Attribute data type                |
| `status`       | Result of the value retrieval      |

Events with a non-zero `status` are not passed to the data queue.

When an attribute is received successfully, a `ZigbeeAttributes` message is populated:

```text
self._message_attribute_cb.set(
    ep=int(endpoint),
    attr=int(attr_id),
    cluster=int(cluster_id),
    src=(
        0x0000 if source_short is None
        else "0x%04x" % (int(source_short) & 0xFFFF)
    ),
    value=str(value)
)
```

The message is then placed in `queue_attribute_cb`, and an event is published through `EventBus`:

```text
self.bus.push(
    self.bus.EVT_ZIGBEE_ATTRIBUTES,
    True
)
```

The actual attribute data is stored in the queue; the EventBus event acts as a notification that new data has arrived.

### Attribute Interpretation

The `value` is not always a ready-to-use application value. Its interpretation depends on the cluster and attribute identifiers.

For example, for a temperature and humidity sensor:

| Cluster ID | Attribute ID | Example value | Interpretation         |
|------------|--------------|--------------:|------------------------|
| `0x0402`   | `0x0000`     |        `2590` | Temperature: 25.90 °C  |
| `0x0405`   | `0x0000`     |        `9900` | Humidity: 99.00%       |
| `0x0001`   | `0x0021`     |         `180` | Battery level: 90%     |
| `0x0001`   | `0x0020`     |          `29` | Battery voltage: 2.9 V |

Value conversion and further telemetry processing are performed by the application or the corresponding data handler.

## Message Queues

Two queues are used to exchange data between Zigbee stack callbacks and the rest of the system:

```text
self.queue_signal_cb = QueueRAM(
    Message,
    circular=True
)

self.queue_attribute_cb = QueueRAM(
    ZigbeeAttributes,
    circular=True
)
```

| Queue                | Message type       | Contents                |
|----------------------|--------------------|-------------------------|
| `queue_signal_cb`    | `Message`          | Zigbee system signals   |
| `queue_attribute_cb` | `ZigbeeAttributes` | Device attribute values |

Both queues use circular mode (`circular=True`).

This separates data reception from subsequent application processing.

`EventBus` notifies the application when new attributes arrive or the device registry changes.

## Information Retrieval Methods

### get_list_devices()

Returns the list of devices registered by the coordinator.

An entry is generated for each device:

```text
{
    "short_addr": device.short_addr,
    "state": device.state,
    "features": device.features
}
```

The internal `_list_devices` dictionary is indexed by the device's short network address.

Example result structure:

```text
{
    7288: {
        "short_addr": 7288,
        "state": {...},
        "features": ("humidity", "temperature")
    }
}
```

The actual contents of `state` and `features` depend on the discovered device capabilities and the data provided by the coordinator.

### get_signals_info()

Returns messages from the `queue_signal_cb` system-signal queue.

Each message contains the signal name, identifier, and status.

The method is intended for diagnostics of Zigbee stack operation.

## Interaction with the Uvoxio Application

`ZigbeeService` is not responsible for application-level sensor processing or user-interface control.

Its purpose is to operate the coordinator, receive data, and make it available to other system components.

Main interaction paths:

| Source       | Mechanism                 | Purpose                                                 |
|--------------|---------------------------|---------------------------------------------------------|
| Zigbee Stack | Callback functions        | Receive system events, devices, and attributes          |
| `EventBus`   | `EVT_ZIGBEE_DEVICE_ADDED` | Notify the application of device registry changes       |
| `EventBus`   | `EVT_ZIGBEE_ATTRIBUTES`   | Notify the application that new attributes have arrived |
| `APPService` | `enable_join()`           | Control device joining permission                       |
| Application  | Message queues            | Retrieve telemetry and diagnostic data                  |

Typical data-processing flow:

```text
             Zigbee Coordinator
                     |
          +----------+----------+
          |                     |
      System signals         Attributes
          |                     |
     _signal_cb()          _attribute_cb()
          |                     |
    queue_signal_cb      queue_attribute_cb
          |                     |
          |                 EventBus
          |                     |
          +----------+----------+
                     |
                 APPService
                     |
          Application logic / MQTT
```

Device joining is controlled separately:

```text
 MQTT / Button / Web
          |
       EventBus
          |
      APPService
          |
  ZigbeeService.enable_join()
          |
  Coordinator.permit_join()
```

## Operational Notes

- The Zigbee coordinator starts only when `ZigbeeService` is enabled. System profiles may exclude the service from the startup set.
- The device registry is stored in `zigbee_devices.json` and restored during initialization.
- Automatic joining permission is controlled by `permit_join_startup`.
- An external call to `enable_join()` is independent of the automatic Permit Join startup setting.
- Callback functions run in the Zigbee stack context. Keep their processing short and avoid long blocking operations.
- Receiving a device object in a discovery callback does not mean that all its attributes have already been received.
- System signals, device discovery, and telemetry reception are separate event streams.

## References

- [uZigbee — source project](https://github.com/mateuszsury/uZigbee)
- [Zigbee 3.0 — Connectivity Standards Alliance](https://csa-iot.org/all-solutions/zigbee/)
