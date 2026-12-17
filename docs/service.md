# Service

`Service` is the base class for Uvoxio functional services. Each service is responsible for a separate device subsystem, such as Wi-Fi, MQTT, Web, Zigbee, a sensor, or LED indicators.

A service implements its own logic but does not manage its lifecycle independently. Supervisor creates the service task, starts it, monitors its completion, and restarts it when required.

The core model is:

- `initialize()` — one-time initialization;
- `step()` — recurring operation;
- `sleep()` — additional dynamic delay;
- `shutdown()` — resource cleanup;
- `Supervisor` — external lifecycle manager.

## 1. Creating a Service

A new service inherits from `Service`:

```python
from uvoxio.core.service import Service


class ExampleService(Service):

    SLEEP = 100
    DEPENDS = []

    async def initialize(self):
        # Prepare resources
        return True

    async def step(self):
        # Main periodic operation
        pass

    async def shutdown(self):
        # Release resources
        pass
```

Supervisor automatically passes shared application objects to the service instance. In most cases, there is no need to create an event queue, profiler, shared parameter buffer, or separate logger manually.

## 2. Constructor and Shared Objects

Base constructor:

```text
def __init__(
    self,
    bus=None,
    profiler=None,
    config=None,
    settings=None,
    params=None,
    logger=None,
    debug=False
):
```

Instance fields:

| Field                | Purpose                                         |
|----------------------|-------------------------------------------------|
| `self.bus`           | Shared application event queue                  |
| `self.profiler`      | Shared Supervisor profiler                      |
| `self.config`        | Configuration for this service                  |
| `self.settings`      | Shared application settings                     |
| `self.params`        | Shared `ParameterBuffer` for runtime parameters |
| `self._logger`       | Shared `FlashJournal` logger                    |
| `self.debug`         | Debug mode                                      |
| `self._state`        | Current service state                           |
| `self.started_at`    | Start time of the current run                   |
| `self.restart_count` | Number of restarts recorded by Supervisor       |
| `self.last_error`    | Most recent service error                       |

Supervisor selects service configuration by class name:

```text
self._config.get(service_class.__name__, {})
```

Therefore, the configuration section must match the class name. For example, `WiFiService` normally uses the `WiFiService` section.

Additional positional arguments passed to `supervisor.register(ServiceClass, *args)` are also passed to the service constructor before the shared keyword arguments.

## 3. Class Attributes

The base class defines lifecycle settings:

| Attribute       | Default | Purpose                                                                           |
|-----------------|--------:|-----------------------------------------------------------------------------------|
| `SLEEP`         |     `0` | Main delay after each `step()` iteration, in ms                                   |
| `DEPENDS`       |    `[]` | Names of services that must be ready before startup                               |
| `AUTO_RESTART`  |  `True` | Allows Supervisor to restart the service automatically                            |
| `MAX_RESTARTS`  |    `10` | Restart limit; `0` means unlimited                                                |
| `COORDINATOR`   | `False` | Special flag: Supervisor assigns its service-lookup method to the `service` field |
| `STARTUP_HEAVY` | `False` | Requests that Supervisor wait for memory stabilization after initialization       |

Example:

```text
class WebService(Service):
    DEPENDS = ["WiFiService",]
    SLEEP = 20
    STARTUP_HEAVY = True
```

`DEPENDS` must contain registered service class names, not Python module paths.

## 4. Lifecycle

Supervisor runs `service.run()` in a separate `uasyncio` task:

```text
asyncio.create_task(service.run())
```

`run()` performs the following sequence:

1. Sets the service state to `STARTING`.
2. Records the start time and clears `last_error`.
3. Calls `initialize()`.
4. If initialization succeeds, sets the state to `RUNNING`.
5. Starts the infinite service loop.
6. If an exception occurs, stores its description and sets the state to `FAILED`.
7. Calls `shutdown()` in the `finally` block.
8. After successful `shutdown()`, sets the state to `STOPPED` unless the previous state was `FAILED`.

Simplified flow:

```text
        Supervisor creates task
                   |
                   v
               STARTING
                   |
             initialize()
                   |
          +--------+--------+
          |                 |
       success             error
          |                 |
          v                 v
       RUNNING            FAILED
          |
        step()
          |
        sleep()
          |
          +------ repeat loop
          |
       completion / cancellation
          |
       STOPPING
          |
       shutdown()
          |
          v
       STOPPED
```

If an error occurs in `step()`, the `FAILED` state is preserved and is not overwritten by a successful `shutdown()`.

## 5. initialize()

```text
async def initialize(self):
    return True
```

Called once each time the service task starts, before the main loop begins.

Use this method to:

- read and validate configuration;
- create driver objects;
- initialize peripherals;
- register callbacks and handlers;
- prepare queues and internal data structures;
- perform required startup operations.

Any return value other than the literal `False` is considered successful. If `False` is returned, the base `run()` raises `RuntimeError`, sets the service state to `FAILED`, and calls `shutdown()`.

A fatal error can also be reported by raising an exception. This also terminates the task and invokes `shutdown()`.

Do not return `False` merely because an external network is not yet available. If the service can wait for a connection, initialization should complete successfully and connection handling should take place in the main loop.

## 6. step()

```text
async def step(self):
    raise NotImplementedError
```

`step()` is the main recurring service operation. It is called by the infinite loop in `run()`.

Typical tasks include:

- checking for new sensor data;
- reading driver state;
- processing incoming events;
- publishing an event to `bus`;
- updating values in `params`;
- executing one step of a state machine.

Example:

```text
class CounterService(Service):

    SLEEP = 1000

    async def initialize(self):
        self.counter = 0
        return True

    async def step(self):
        self.counter += 1
        # Process the current iteration here
```

### Requirements for step()

- The method must be asynchronous.
- Do not perform long blocking operations.
- Do not use `time.sleep()` — it blocks the event loop.
- Use `await asyncio.sleep_ms()` or asynchronous driver methods for delays.
- Avoid creating large temporary objects on every iteration unless necessary.
- Handle transient errors locally if they should not cause the service to restart.

An exception raised from `step()` terminates `run()`. Supervisor detects the completed task and handles it according to the restart settings.

## 7. Delays: SLEEP and sleep()

After each `step()`, the base loop executes:

```text
await self.sleep()

if self.SLEEP:
    await asyncio.sleep_ms(self.SLEEP)
```

These are two different mechanisms.

### SLEEP Attribute

A fixed delay after every `step()` iteration, in milliseconds:

```text
class SensorService(Service):
    SLEEP = 100
```

### sleep() Method

```text
async def sleep(self):
    return None
```

This method provides an additional dynamic delay that is not included in profiler measurements. It can be overridden, for example, to change the polling frequency depending on the current state:

```text
async def sleep(self):
    if not self.connected:
        await asyncio.sleep_ms(1000)
```

If an overridden `sleep()` already waits for some time, the base `run()` still adds `SLEEP` when it is non-zero. Account for this to avoid an unintended double delay.

## 8. shutdown()

```text
async def shutdown(self):
    return None
```

Called from the `finally` block of `run()`. Therefore, it is executed after normal completion, an error, or cancellation of the Supervisor task.

Use this method to:

- stop internal service tasks;
- unregister callbacks and interrupt handlers;
- close files and network connections;
- stop drivers;
- release native resources;
- put peripherals into a safe state.

`shutdown()` should preferably be idempotent: calling it more than once must not cause errors if a resource has already been stopped or was never created.

It is especially important to account for partially completed `initialize()` calls. An error may occur after some resources have been created but before others are initialized. Check that resources exist before releasing them.

If `shutdown()` raises an exception, the service enters the `FAILED` state. If another error occurred earlier, its description is preserved.

Supervisor cannot automatically know which resources a particular driver created. Releasing those resources is the service's responsibility.

## 9. States

`ServiceState` defines the following states:

| State           | Value | Description                                             |
|-----------------|------:|---------------------------------------------------------|
| `STOPPED`       |     0 | Service is stopped                                      |
| `STARTING`      |     1 | `initialize()` is running                               |
| `RUNNING`       |     2 | Initialization is complete and the main loop is running |
| `STOPPING`      |     3 | `shutdown()` is running                                 |
| `FAILED`        |     4 | An error has occurred                                   |
| `REBOOT_NEEDED` |     5 | The service has requested a hardware reboot             |
| `PAUSED`        |     6 | The service has been paused through `pause()`           |

Access the state using:

```text
service.state
```

The `ready` property returns `True` only when the state is `RUNNING`:

```text
service.ready
```

This means that `initialize()` completed successfully. It does not guarantee a Wi-Fi connection, MQTT broker availability, or readiness of a remote device.

## 10. Pause and Resume

```text
service.pause()
service.resume()
```

These methods control an internal `asyncio.Event`.

`pause()` clears the event. At the next check, `_wait_if_paused()` moves the service to `PAUSED` and waits. `resume()` sets the event, after which the service returns to `RUNNING`.

Pausing does not interrupt a `step()` call that is already in progress; it takes effect at the beginning of the next iteration.

It also does not automatically stop additional tasks created by the service. Those tasks require separate coordination.

## 11. Reboot Request

```text
self.reboot()
```

This method sets the service state to `REBOOT_NEEDED`. Supervisor detects the state after the task finishes, calls `rebooting()` on registered services, and executes `machine.reset()`.

The hook can be overridden:

```text
async def rebooting(self):
    return None
```

It is intended for hardware-reset preparation: saving important data, completing writes, and safely shutting down equipment.

`reboot()` only changes the state. It does not interrupt the current `step()` immediately. The service loop must finish so that Supervisor can process the request.

## 12. Logging

Use the following method for service messages:

```text
self.logger("Sensor initialized")
```

When `debug=True`, the message is printed to the console. If a shared journal has been provided, the message is also added through `append()`.

Journal write errors must not stop the service. Account for Flash endurance: do not write every `step()` iteration unless necessary.

## 13. Service Information

The `info` property returns an updated dictionary:

```text
{
    "name": "ExampleService",
    "depends": (),
    "state": ServiceState.RUNNING,
    "uptime": 123,
    "restarts": 0,
    "last_error": None,
}
```

Fields:

- `name` — class name;
- `depends` — declared dependencies;
- `state` — current state;
- `uptime` — time elapsed since the current run started;
- `restarts` — restart count provided by Supervisor;
- `last_error` — most recent error description.

The `uptime`, `state`, `depends`, `ready`, and `reboot_needed` properties are also available.

`uptime` is calculated using `time.time()` from the start of `run()`. The counter is reset when the service starts again.

## 14. Profiling

If Supervisor provides a profiler, the base `run()` wraps each `step()` call:

```text
await self.profiler.profile(
    self.__class__.__name__,
    self.step
)
```

If no profiler is available, `step()` is called directly.

Only the execution of `step()` is profiled automatically. The full duration of `initialize()`, `sleep()`, and `shutdown()` is not included.

## 15. Interaction with Other Services

All services receive the shared `bus`. Use the event queue interface for event exchange rather than modifying another service's internal fields directly.

Recommended model:

- the service that owns a resource publishes an event when its state changes;
- the coordinating service processes the event;
- shared runtime parameters are stored in `params`;
- application settings are available through `settings`;
- service-specific configuration is available through `config`.

Do not mix persistent configuration, dynamic parameters, and events: they are different mechanisms with different purposes.

If direct access to another service is required, first determine whether it is a real dependency. For events that do not require a synchronous response, `bus` is preferable.

## 16. Minimal Example

```text
import asyncio
from machine import Pin
from uvoxio.core.service import Service


class BlinkyService(Service):

    SLEEP = 0

    async def initialize(self):
        self.led = Pin(8, Pin.OUT)
        self.led_state = 0
        self.interval = self.config.get("interval", 500)
        self.logger("Blinky initialized")
        return True

    async def step(self):
        self.led_state = 1 - self.led_state
        self.led.value(self.led_state)

    async def sleep(self):
        await asyncio.sleep_ms(self.interval)

    async def shutdown(self):
        if hasattr(self, "led"):
            self.led.value(0)
        self.logger("Blinky stopped")
```

In this example, the delay is implemented inside `sleep()`, so `SLEEP` is zero. `SLEEP` can be used for a fixed interval, but there is usually no need to combine both waiting mechanisms.

## 17. Development Recommendations

1. Inherit from `Service`; do not create a custom infinite loop instead of the base `run()`.
2. Perform one-time preparation in `initialize()`.
3. Keep the recurring operation in `step()` short.
4. Use asynchronous waits for all long-running operations.
5. Release created resources in `shutdown()`.
6. Do not block the event loop with synchronous I/O or long computations.
7. Use `DEPENDS` when another service is genuinely required for initialization.
8. Do not treat `ready` as proof that an external network is available.
9. Account for temporary object allocation, GC, and memory fragmentation in MicroPython.
10. Set `STARTUP_HEAVY = True` for services with heavy initialization.
11. Do not perform long operations inside native-library callbacks; enqueue the data and process it in `step()`.
12. Ensure that `shutdown()` remains safe after a partially completed `initialize()`.
