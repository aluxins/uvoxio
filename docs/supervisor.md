# Supervisor

`Supervisor` manages the lifecycle of Uvoxio services and periodically monitors the system state.

## Main Responsibilities

- creating and registering service instances;
- passing shared system objects to services;
- starting services while respecting their dependencies;
- monitoring asynchronous tasks and restarting completed tasks when required;
- monitoring free RAM and running garbage collection;
- servicing the Watchdog;
- collecting and storing diagnostic information;
- coordinating a controlled device reboot.

## Startup Profiles

Supervisor can use profiles defined in `CONFIG["System"]`. A profile contains a list of permitted services and optional service configuration overrides (`service_config`). The selected profile is read from the `SYSTEM_PROFILE` setting; if it is not present, `default_profile` is used.

Services that are not included in the selected profile are not imported during string-based registration, are not instantiated, and do not consume memory. This is especially important for optional subsystems with large modules, such as Zigbee and Web.

Example:

```text
sup = Supervisor(
    config=CONFIG,
    settings=settings,
    params=params,
)
```

Changing the profile requires a reboot because the service set is determined before the main loop starts:

```text
sup.request_profile("normal")
```

The method validates the profile name, stores `SYSTEM_PROFILE`, and initiates a controlled reboot through the Supervisor main loop.

Service dependencies are divided into two types:

- `DEPENDS` — mandatory dependencies; they must be registered and ready before the service starts.
- `OPTIONAL_DEPENDS` — dependencies that are expected only when they are enabled in the selected profile.

`APPService` requires `WiFiService` and `BlinkyService`. Web, MQTT, NTP, and Zigbee are optional; the application checks whether their instances are available before using them.

## 1. Construction and Infrastructure

Constructor:

```text
Supervisor(config, settings, params, timeout=5000, debug=False, auto_threshold=False)
```

- `config` — shared application configuration; each service section is selected by its class name.
- `settings` — shared settings object (`BaseSettings`).
- `params` — shared `ParameterBuffer`.
- `timeout` — hardware watchdog timeout, in ms.
- `debug` — diagnostic output; the watchdog is not created in this mode.
- `auto_threshold` — enables automatic adjustment of the GC threshold when free memory is low.

When created, Supervisor initializes:

- `EventQueue` — shared event queue (`self._bus`);
- service registry (`self.services`);
- `Profiler` — shared profiler;
- `FlashJournal` — circular log at `/flash/logs` (8 segments of 4096 bytes);
- hardware `machine.WDT`, if `debug=False`.

The initial garbage-collection threshold is also set: `gc.threshold(16 * 1024)`.

Each service receives the shared `bus`, `profiler`, `settings`, `params`, `logger`, its own `config`, and the `debug` flag.

## 2. Service Registration

The `register(service, *args)` method accepts a service class or a string path:

```text
supervisor.register("services.wifi.WiFiService")
supervisor.register("services.web.WebService")
```

For a string path, `_load_service_class()` is called. The module is imported using `__import__()`, the class is obtained using `getattr()`, and `gc.collect()` is called after the import.

An instance of the class is then created. The registry key is `service_class.__name__`. Registering another class with the same name raises `ValueError`.

Supervisor stores services in the `services` registry. Each entry has the following structure:

```text
{
    "service": service_instance,
    "task": None,
    "enabled": True,
    "restarts": 0,
    "next_start": 0,
}
```

`task` stores the asyncio task, `enabled` controls whether the service may start, `restarts` counts restarts, and `next_start` specifies the earliest time for the next start.

String-based registration is useful in MicroPython because services do not need to be imported in advance. However, `services/__init__.py` must not import every service module, or lazy loading loses its purpose. `gc.collect()` releases unreachable Python objects, but does not unload an imported module from `sys.modules`.

If a service defines `COORDINATOR = True`, Supervisor assigns its `service` field a reference to the `Supervisor.service()` method, which looks up a registered service by name.

The following shared objects are passed to the service constructor:

| Argument   | Purpose                                                              |
|------------|----------------------------------------------------------------------|
| `bus`      | Shared `EventQueue`                                                  |
| `profiler` | Shared `Profiler` instance                                           |
| `config`   | Service configuration from the section named after the service class |
| `settings` | Shared application settings (`BaseSettings`)                         |
| `params`   | Shared runtime parameter buffer (`ParameterBuffer`)                  |
| `logger`   | Supervisor logging function                                          |
| `debug`    | Debug-mode flag                                                      |

## 3. Dependencies

Dependencies are declared using class names:

```text
class WebService(Service):
    DEPENDS = ["WiFiService",]
```

`validate_dependencies()` checks that all declared services have been registered. A missing dependency raises `ValueError`.

Before starting a service, Supervisor checks that `service.ready` is `True` for all its dependencies. In the base `Service` class, this means the state is `RUNNING`, i.e. `initialize()` completed successfully.

`ready` does not guarantee that an external system is available. For example, WiFiService may complete initialization while still connecting to an access point. If a dependent service requires an established connection, it must additionally check the Wi-Fi state or respond to the corresponding event.

Supervisor does not perform topological sorting. It iterates over services in registration order and starts those whose dependencies are ready. Circular dependencies are not detected separately and will prevent the affected services from starting.

## 4. Main Loop and Startup Sequence

The main loop is started with:

```text
await supervisor.run()
```

`validate_dependencies()` is called first. The loop then repeats every `SLEEP = 250` ms:

1. Check free MicroPython memory.
2. Process completed tasks.
3. Wait for the current initialization/memory-stabilization step to finish or select the next service.
4. Generate a periodic diagnostic report.
5. Process a hardware reboot request.
6. Feed the watchdog.
7. Pause the loop.

`_start_next()` selects the first service that is enabled, has no active task, has reached its `next_start` time, and has ready dependencies. Before startup, `gc.collect()` is called, followed by:

```text
item["task"] = asyncio.create_task(service.run())
```

Supervisor tracks only one service being started at a time (`_startup_name`). Services run concurrently after startup, but their initial initialization is sequential: the next service is not started until the previous service has completed `initialize()` and, if required, its memory-stabilization wait.

## 5. Memory Stabilization Wait

For a service with `STARTUP_HEAVY = True`, Supervisor additionally waits for memory usage to stabilize after successful `initialize()`. This is useful for components that allocate large native structures or initialize heavy libraries.

Parameters:

| Constant          |     Value | Purpose                                   |
|-------------------|----------:|-------------------------------------------|
| `STABLE_INTERVAL` |    750 ms | Interval between measurements             |
| `STABLE_SAMPLES`  |         3 | Number of consecutive stable measurements |
| `STABLE_DELTA`    | 768 bytes | Allowed measurement variation             |
| `STABLE_TIMEOUT`  |   6000 ms | Maximum wait time                         |

`_heap_snapshot()` collects free MicroPython memory, free IDF heap memory, and the largest contiguous free IDF heap block. Stability is determined by changes in `gc.mem_free()` and the largest IDF heap block compared with the previous measurement.

After three consecutive stable measurements, `gc.collect()` is called and the next service is started. The wait also ends when the timeout expires. The `heap settle timeout` message is a warning that memory did not stabilize within the allotted time; it is not a service error.

The additional wait is skipped for regular services (`STARTUP_HEAVY = False`).

## 6. Memory Monitoring and GC

Supervisor thresholds:

```text
MIN_RAM = 12 * 1024
MIN_STEP_GC = 8192
GC_THRESHOLD = 16 * 1024
```

If `gc.mem_free()` falls below `MIN_RAM`, Supervisor logs `LOW RAM`, calls `self._profiler.collect_gc()`, and, when `auto_threshold=True`, adjusts the threshold:

```text
free = gc.mem_free()
alloc = gc.mem_alloc()
gc.threshold(alloc + max(free // 4, self.MIN_STEP_GC))
```

Python heap and native ESP-IDF memory must be distinguished. `gc.collect()` releases unreachable Python objects but does not directly release native allocations. IDF heap information is obtained through `esp32.idf_heap_info(esp32.HEAP_DATA)` when that API is available in the firmware.

## 7. Task Completion and Restarts

On each loop iteration, Supervisor checks `task.done()`. A completed task is removed from the registry entry.

If the service state is `REBOOT_NEEDED`, the global reboot flag is set. Otherwise, when `enabled=True` and `AUTO_RESTART=True`, the restart counter is incremented. The next start is scheduled after 1000 ms to avoid a rapid crash/restart loop.

Base service parameters:

```text
AUTO_RESTART = True
MAX_RESTARTS = 10
```

If `MAX_RESTARTS == 0`, the limit is disabled. With a value of 10, the service is disabled when the counter becomes greater than 10.

**Current implementation detail:** when `AUTO_RESTART=False`, the task reference is cleared, but `enabled` remains `True`. `_start_next()` may therefore select the service again. As a result, `AUTO_RESTART=False` alone is not sufficient in the current implementation to guarantee that the service will not be restarted. If this behavior is required, task-completion handling or the `_start_next()` check must be extended.

Supervisor does not automatically stop already-running dependent services when one of their dependencies fails. Dependency readiness is checked before a new task is started.

## 8. Stop and Manual Restart

```text
await supervisor.stop("WebService")
await supervisor.restart("WebService")
```

`stop()` prevents further starts (`enabled=False`), cancels the current task, and waits for it to finish. Task cancellation executes the `finally` block in `Service.run()`, which calls `shutdown()`.

`restart()` cancels the current task, enables the service, and sets `next_start` to the current time. A new task is not created directly by `restart()`; it is created on the next main-loop iteration when dependencies are ready.

Both methods return `False` if the service is not found; otherwise, they return `True`.

## 9. Hardware Reboot

A service requests a reboot by calling `self.reboot()`, which sets its state to `REBOOT_NEEDED`.

After the task finishes, Supervisor sets `_reboot`. Before calling `machine.reset()`, it sequentially invokes `rebooting()` on all registered services. This hook is intended for saving important data and preparing hardware for reset.

## 10. Watchdog

When `debug=False`, Supervisor creates `machine.WDT(timeout=timeout)`. On each main-loop iteration, it calls `self.wdt.feed()`.

If the main loop stops running, the watchdog can initiate a hardware reset. In debug mode, the watchdog is disabled so that REPL, Thonny, or debugger pauses do not cause unexpected resets.

## 11. Profiling and Logging

One `Profiler` instance is shared with all services. The base `Service.run()` uses it to measure `step()` execution time.

`get_report()` generates a string containing:

- timestamp;
- task states;
- profiler statistics;
- RAM measurement data.

The report is written every `LOGGING_INTERVAL = 12_000` ms. `logger()` prints messages to the console when `debug=True` and appends them to `FlashJournal`. A journal write error must not stop Supervisor.

## 12. Getting a Service Instance

```text
wifi = supervisor.service("WiFiService")
```

The method returns the registered service instance or `None`. Direct access is useful for administrative operations from the application coordinator, while normal event exchange between services uses the shared `bus`.

## 13. Constants

| Constant           |     Value | Purpose                              |
|--------------------|----------:|--------------------------------------|
| `MIN_RAM`          |     12 KB | Low free-memory threshold            |
| `SLEEP`            |    250 ms | Main-loop interval                   |
| `LOGGING_INTERVAL` | 12,000 ms | Report interval                      |
| `MIN_STEP_GC`      |      8 KB | Minimum addition to the GC threshold |
| `GC_THRESHOLD`     |     16 KB | Initial GC threshold                 |
| `STABLE_INTERVAL`  |    750 ms | Memory measurement interval          |
| `STABLE_SAMPLES`   |         3 | Number of stable measurements        |
| `STABLE_DELTA`     | 768 bytes | Allowed variation                    |
| `STABLE_TIMEOUT`   |   6000 ms | Stabilization timeout                |

## 14. Practical Recommendations

1. Register all services before calling `await supervisor.run()`.
2. Declare only dependencies that are genuinely required.
3. Do not confuse `ready` with availability of an external network or device.
4. Use `STARTUP_HEAVY=True` for services with heavy initialization.
5. Avoid circular dependencies.
6. Remember that Python GC and IDF heap are separate memory areas.
7. Implement a correct `shutdown()` in each service.
8. When diagnosing native-component failures, prevent uncontrolled repeated initialization after a partially completed startup.

## Relationship to the Rest of the Architecture

Supervisor manages service lifecycles. It does not replace the application coordinator: event processing and business-logic coordination remain the responsibility of Service App.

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

## Current Implementation Boundaries

Supervisor restarts completed tasks, but this alone does not guarantee successful service recovery after every possible error. In particular, there is no separate exponential-backoff policy or analysis of the reason a task terminated.

The watchdog is serviced by the Supervisor main loop. It therefore detects situations in which this loop stops calling `feed()` within the configured timeout; it is not a separate watchdog for each service task.
