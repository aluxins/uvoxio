import time
import asyncio
import gc
import machine

from uvoxio.core.base_settings import BaseSettings
from uvoxio.core.flash_journal.flash_journal import FlashJournal
from uvoxio.core.parameter_buffer import ParameterBuffer
from uvoxio.core.profiler import Profiler
from uvoxio.core.queues.event_queue import EventQueue
from uvoxio.core.helpers import print_heap
from uvoxio.core.health import Health


class Supervisor:
    """
    Supervisor manages service registration, sequential startup,
    shutdown, and service restart.

    Before launching the next service, the system waits for the MicroPython and IDF heap
    memory to stabilize following the initialization of the previous service.
    """

    MIN_RAM = 12 * 1024         # Low free-memory threshold
    SLEEP = 250                 # ms: Main loop interval
    LOGGING_INTERVAL = 12_000   # ms: Reporting interval
    MIN_STEP_GC = 8192          # Minimum increment to the GC threshold
    GC_THRESHOLD = 16 * 1024    # Initial GC threshold

    # Memory stabilization check parameters.
    STABLE_INTERVAL = 750       # ms: Interval between memory measurements
    STABLE_SAMPLES = 3          # Number of stable measurements
    STABLE_DELTA = 768          # Allowed change in free memory
    STABLE_TIMEOUT = 6000       # ms: Wait timeout

    def __init__(
        self,
        config,
        settings: BaseSettings,
        params: ParameterBuffer,
        timeout=5000,
        debug=False,
        auto_threshold=False,
        profile=None
    ):
        self._config = config
        self._settings = settings

        # The profile defines which services will be
        # imported and registered.
        system_config = self._config.get("System", {})
        self._profiles = system_config.get("profiles", {})
        self._profile_key = system_config.get("profile_key", "SYSTEM_PROFILE")
        self._default_profile = system_config.get("default_profile", "configuration")

        self.profile = profile or self._settings.get(
            self._profile_key,
            self._default_profile
        )

        self._profile_config = self._profiles.get(self.profile)
        if self._profiles and self._profile_config is None:
            raise ValueError("Unknown system profile: " + str(self.profile))

        self._active_services = (
            self._profile_config.get("services", ())
            if self._profile_config is not None
            else None
        )
        self._profile_service_config = (
            self._profile_config.get("service_config", {})
            if self._profile_config is not None
            else {}
        )
        self._params = params
        self._auto_threshold = auto_threshold
        self.debug = debug

        self._bus = None
        self.wdt = None
        self._profiler = None
        self._logger = None
        self._health = None
        self.services = {}

        self._reboot = False
        self._startup_name = None
        self._settle_started = None
        self._stable_count = 0
        self._last_heap_sample = None
        self._last_log = time.ticks_ms()

        self._initialize(timeout)

    def _initialize(self, timeout):

        if not self.debug:
            self.wdt = machine.WDT(
                timeout=timeout
            )

        self._health = Health()

        self._bus = EventQueue(
            self._config.get("bus", {})
        )

        self._profiler = Profiler()

        self._logger = FlashJournal(
            "/flash/logs",
            segment_count=8,
            segment_size=4096,
            circular=True
        )

        self._logger.open()

        gc.threshold(self.GC_THRESHOLD)

    def service_enabled(self, name):
        """Check whether the selected profile enables the service."""
        if self._active_services is None:
            return True
        return name in self._active_services

    def register(self, service, *args):
        # For string-based registration, the class name can be determined without importing the module.
        # This avoids loading modules such as uzigbee in profiles that do not include Zigbee.
        if isinstance(service, str):
            class_name = service.rsplit(".", 1)[-1]
            if not self.service_enabled(class_name):
                if self.debug:
                    print("Supervisor: service disabled by profile:", class_name)
                return None
            service_class = self._load_service_class(service)
        else:
            service_class = service
            class_name = service_class.__name__
            if not self.service_enabled(class_name):
                if self.debug:
                    print("Supervisor: service disabled by profile:", class_name)
                return None

        name = service_class.__name__

        if name in self.services:
            raise ValueError("Service already registered: " + name)

        service_config = self._config.get(name, {})
        overrides = self._profile_service_config.get(name)
        if overrides:
            # Do not modify the global application configuration.
            merged_config = dict(service_config)
            merged_config.update(overrides)
            service_config = merged_config

        service = service_class(
            *args,
            bus=self._bus,
            profiler=self._profiler,
            config=service_config,
            settings=self._settings,
            params=self._params,
            logger=self._logger,
            health=self._health,
            debug=self.debug
        )

        if self.debug:
            print_heap(f"After instance {name}")

        gc.collect()

        if service.COORDINATOR:
            service.service = self.service
            service.supervisor = self

        self.services[name] = {
            "service": service,
            "task": None,
            "enabled": True,
            "restarts": 0,
            "next_start": 0,
        }
        return service

    def _load_service_class(self, path):
        module_name, class_name = path.rsplit(".", 1)

        module = __import__(
            module_name,
            None,
            None,
            (class_name,)
        )

        if self.debug:
            print_heap(f"After import {class_name}")

        gc.collect()

        return getattr(module, class_name)

    def validate_dependencies(self):
        """Check required dependencies and enabled optional dependencies."""
        for name, item in self.services.items():
            service = item["service"]

            for dep in service.DEPENDS:
                if dep not in self.services:
                    raise ValueError(
                        "Service '%s' depends on unregistered service '%s'"
                        % (name, dep)
                    )

            for dep in getattr(service, "OPTIONAL_DEPENDS", ()):
                if self.service_enabled(dep) and dep not in self.services:
                    raise ValueError(
                        "Service '%s' has enabled optional dependency '%s' "
                        "which was not registered" % (name, dep)
                    )

    def _dependencies_ready(self, service):
        for dep in service.DEPENDS:
            item = self.services.get(dep)
            if item is None or not item["service"].ready:
                return False

        for dep in getattr(service, "OPTIONAL_DEPENDS", ()):
            # Optional dependencies disabled by the profile do not block startup.
            if not self.service_enabled(dep):
                continue
            item = self.services.get(dep)
            if item is None or not item["service"].ready:
                return False

        return True

    def service(self, name):
        item = self.services.get(name)
        return item["service"] if item else None

    def request_profile(self, profile):
        """Save the new profile and request a device reboot."""
        if profile not in self._profiles:
            raise ValueError("Unknown system profile: " + str(profile))

        if profile == self.profile:
            return False

        # SecureConfig.set() persists the change to flash immediately.
        self._settings.set(self._profile_key, profile)
        self.logger("System profile change: %s -> %s" % (self.profile, profile))
        self._reboot = True
        return True

    async def stop(self, name):
        item = self.services.get(name)
        if item is None:
            return False

        item["enabled"] = False
        task = item["task"]
        item["task"] = None

        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except BaseException:
                pass

        if self._startup_name == name:
            self._clear_startup()
        return True

    async def restart(self, name):
        item = self.services.get(name)
        if item is None:
            return False

        task = item["task"]
        item["task"] = None

        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except BaseException:
                pass

        item["enabled"] = True
        item["next_start"] = time.ticks_ms()
        if self._startup_name == name:
            self._clear_startup()
        return True

    async def run(self):
        self.validate_dependencies()
        self.logger("Supervisor started with profile: " + str(self.profile))

        while True:
            now = time.ticks_ms()

            # Run manual GC only when MicroPython free heap is low.
            free = gc.mem_free()
            if free < self.MIN_RAM:
                self.logger("LOW RAM < %d" % free)
                self._profiler.collect_gc()
                if self._auto_threshold:
                    self._tune_gc()

            # Completed tasks: do not restart them while the previous task is still running.
            for name, item in self.services.items():
                task = item["task"]
                if task is not None and task.done():
                    item["task"] = None

                    if self._startup_name == name:
                        self._clear_startup()

                    service = item["service"]
                    if service.reboot_needed:
                        self._reboot = True
                        continue

                    if item["enabled"] and service.AUTO_RESTART:
                        item["restarts"] += 1
                        service.restart_count = item["restarts"]

                        if service.MAX_RESTARTS and item["restarts"] > service.MAX_RESTARTS:
                            item["enabled"] = False
                            self.logger("Restart limit reached: " + name)
                        else:
                            # A short delay prevents a rapid error loop.
                            item["next_start"] = time.ticks_add(now, 1000)
                            self.logger("Service stopped; restart scheduled: " + name)

            if self._startup_name is not None:
                self._settle_startup(now)
            else:
                self._start_next(now)

            # Periodic report.
            if time.ticks_diff(now, self._last_log) >= self.LOGGING_INTERVAL:
                self.logger(self.get_report())
                self._last_log = now

            if self._reboot:
                self.logger("Rebooting the device.")
                for item in self.services.values():
                    try:
                        await item["service"].rebooting()
                    except Exception as exc:
                        self.logger("Reboot hook error: " + repr(exc))
                await asyncio.sleep_ms(20)
                machine.reset()

            if self.wdt:
                self.wdt.feed()

            await asyncio.sleep_ms(self.SLEEP)

    def _start_next(self, now):
        for name, item in self.services.items():
            if not item["enabled"] or item["task"] is not None:
                continue

            if time.ticks_diff(now, item["next_start"]) < 0:
                continue

            service = item["service"]
            if not self._dependencies_ready(service):
                continue

            gc.collect()

            item["task"] = asyncio.create_task(service.run())
            self._startup_name = name
            self._settle_started = None
            self._stable_count = 0
            self._last_heap_sample = None

            if self.debug:
                print_heap(f"Supervisor: starting {name}")
            return

    def _settle_startup(self, now):
        name = self._startup_name
        item = self.services.get(name)

        if item is None:
            self._clear_startup()
            return

        task = item["task"]
        if task is None or task.done():
            self._clear_startup()
            return

        service = item["service"]

        # Regular services do not block the startup of subsequent services.
        if not getattr(service, "STARTUP_HEAVY", False):
            self._clear_startup()
            return

        # Heavy services must complete initialization.
        if not service.ready:
            return

        if not service.STARTUP_HEAVY:
            self._clear_startup()
            return

        if self._settle_started is None:
            self._settle_started = now
            self._stable_count = 0
            self._last_heap_sample = self._heap_snapshot()
            return

        if time.ticks_diff(now, self._settle_started) >= self.STABLE_TIMEOUT:
            if self.debug:
                print("Supervisor: heap settle timeout:", name)
            gc.collect()
            self._clear_startup()
            return

        if time.ticks_diff(now, self._last_heap_sample[0]) < self.STABLE_INTERVAL:
            return

        current = self._heap_snapshot()
        previous = self._last_heap_sample
        self._last_heap_sample = current

        # Compare MicroPython free heap with the largest available IDF block.
        stable = (
            abs(current[1] - previous[1]) <= self.STABLE_DELTA
            and abs(current[2] - previous[2]) <= self.STABLE_DELTA
        )

        if stable:
            self._stable_count += 1
        else:
            self._stable_count = 0

        if self._stable_count >= self.STABLE_SAMPLES:
            gc.collect()
            if self.debug:
                print("Supervisor: heap stable after", name, current[1:])
            self._clear_startup()

    def _heap_snapshot(self):
        """(ticks_ms, micropython_free, idf_free, idf_largest)."""
        py_free = gc.mem_free()
        idf_free = -1
        idf_largest = -1

        try:
            import esp32
            heaps = esp32.idf_heap_info(esp32.HEAP_DATA)
            if heaps:
                # The ESP32-C6 usually has a single primary HEAP_DATA region.
                # If multiple regions exist, use the total free memory and the largest block.
                idf_free = 0
                idf_largest = 0
                for heap in heaps:
                    total, free, largest, minimum = heap
                    idf_free += free
                    if largest > idf_largest:
                        idf_largest = largest
        except Exception:
            pass

        return (time.ticks_ms(), py_free, idf_free, idf_largest)

    def _clear_startup(self):
        self._startup_name = None
        self._settle_started = None
        self._stable_count = 0
        self._last_heap_sample = None

    def _tune_gc(self):
        free = gc.mem_free()
        alloc = gc.mem_alloc()
        gc.threshold(alloc + max(free // 4, self.MIN_STEP_GC))

    def get_report(self):
        tasks = " ".join(
            "%s:%s" % (
                name,
                bool(item["task"] is not None and not item["task"].done())
            )
            for name, item in self.services.items()
        )
        return (
            "%s | Profile: %s | Tasks: [%s] | Profiler: %s | RAM: %s"
            % (
                time.time(),
                self.profile,
                tasks,
                self._profiler.report(),
                self._profiler.get_samples()
            )
        )

    def logger(self, message):
        if self.debug:
            print(message)

        if self._logger is None:
            return

        try:
            self._logger.append(message)
        except Exception as exc:
            if self.debug:
                print("Flash logger error:", exc)
