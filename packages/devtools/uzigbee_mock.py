"""
uzigbee_mock.py — developer-mode emulator for the uzigbee API used by ZigbeeService.

Emulates one temperature/humidity sensor and its battery reports.
This is not a Zigbee protocol or RF simulator.
"""
import time

SIGNAL_SKIP_STARTUP = 0x01
SIGNAL_DEVICE_ANNOUNCE = 0x02
SIGNAL_FORMATION = 0x0B
SIGNAL_DEVICE_ASSOCIATED = 0x12
SIGNAL_PRODUCTION_CONFIG_READY = 0x17
SIGNAL_DEVICE_AUTHORIZED = 0x2F
SIGNAL_DEVICE_UPDATE = 0x30
SIGNAL_PERMIT_JOIN_STATUS = 0x36

_SIGNAL_NAMES = {
    SIGNAL_SKIP_STARTUP: "skip_startup",
    SIGNAL_DEVICE_ANNOUNCE: "device_announce",
    SIGNAL_FORMATION: "formation",
    SIGNAL_DEVICE_ASSOCIATED: "device_associated",
    SIGNAL_PRODUCTION_CONFIG_READY: "production_config_ready",
    SIGNAL_DEVICE_AUTHORIZED: "device_authorized",
    SIGNAL_DEVICE_UPDATE: "device_update",
    SIGNAL_PERMIT_JOIN_STATUS: "permit_join_status",
}


def signal_name(signal_id):
    return _SIGNAL_NAMES.get(int(signal_id), "unknown")


def _ticks_ms():
    if hasattr(time, "ticks_ms"):
        return time.ticks_ms()
    return int(time.time() * 1000)


def _ticks_add(value, delta):
    if hasattr(time, "ticks_add"):
        return time.ticks_add(value, delta)
    return value + delta


def _ticks_diff(a, b):
    if hasattr(time, "ticks_diff"):
        return time.ticks_diff(a, b)
    return a - b


class MockDevice:
    def __init__(self, short_addr=0x1C78):
        self.short_addr = int(short_addr) & 0xFFFF
        self.ieee_addr = None
        self.features = ("humidity", "temperature")

    def endpoints(self):
        return (1,)


class Coordinator:
    """Subset of Coordinator used by the current ZigbeeService."""

    def __init__(
        self,
        sensor_interval_ms=60_000,
        short_addr=0x1C78,
        temperature=25.00,
        humidity=60.00,
        battery_percent=90,
        battery_voltage=2.9,
        **kwargs
    ):
        # Accept real Coordinator options without requiring the native module.
        self.config = kwargs
        self.sensor_interval_ms = max(500, int(sensor_interval_ms))
        self.device = MockDevice(short_addr)
        self.temperature = float(temperature)
        self.humidity = float(humidity)
        self.battery_percent = int(battery_percent)
        self.battery_voltage = float(battery_voltage)

        self._signal_cb = None
        self._attribute_cb = None
        self._device_added_cb = None
        self._started = False
        self._permit_join = False
        self._join_stage = 0
        self._join_due = 0
        self._next_report = 0
        self._report_count = 0

    def on_signal(self, callback):
        self._signal_cb = callback

    def on_attribute(self, callback):
        self._attribute_cb = callback

    def on_device_added(self, callback):
        self._device_added_cb = callback

    def on_device_updated(self, callback):
        self._device_added_cb = callback

    def start(self, form_network=True):
        if self._started:
            return
        self._started = True
        self._emit_signal(SIGNAL_PRODUCTION_CONFIG_READY, -1)
        self._emit_signal(SIGNAL_SKIP_STARTUP, 0)
        if form_network:
            self._emit_signal(SIGNAL_FORMATION, 0)

    def permit_join(self, duration=255, auto_discover=True):
        if not self._started:
            raise RuntimeError("Mock coordinator has not been started")
        self._permit_join = True
        self._join_stage = 0
        self._join_due = _ticks_add(_ticks_ms(), 1200)
        self._emit_signal(SIGNAL_PERMIT_JOIN_STATUS, 0)

    def process_pending_discovery(self, max_items=4):
        """Advance the simulated join sequence and emit periodic reports."""
        if not self._started:
            return 0

        now = _ticks_ms()
        processed = 0

        if self._permit_join and self._join_stage < 4:
            if _ticks_diff(now, self._join_due) >= 0:
                if self._join_stage == 0:
                    self._emit_signal(SIGNAL_DEVICE_ASSOCIATED, 0)
                elif self._join_stage == 1:
                    self._emit_signal(SIGNAL_DEVICE_UPDATE, 0)
                    if self._device_added_cb is not None:
                        self._device_added_cb(self.device)
                elif self._join_stage == 2:
                    self._emit_signal(SIGNAL_DEVICE_ANNOUNCE, 0)
                elif self._join_stage == 3:
                    self._emit_signal(SIGNAL_DEVICE_AUTHORIZED, 0)
                    self._next_report = _ticks_add(now, 500)

                self._join_stage += 1
                self._join_due = _ticks_add(now, 250)
                processed += 1

        if self._join_stage >= 4 and _ticks_diff(now, self._next_report) >= 0:
            self._emit_sensor_report()
            self._next_report = _ticks_add(now, self.sensor_interval_ms)
            processed += 1

        return processed

    def stop(self):
        self._started = False
        self._permit_join = False
        self._join_stage = 0

    def _emit_signal(self, signal_id, status):
        if self._signal_cb is not None:
            self._signal_cb(signal_id, status)

    def _emit_attribute(self, cluster_id, attr_id, value, data_type):
        if self._attribute_cb is not None:
            # Same seven-argument callback form handled by ZigbeeService.
            self._attribute_cb(
                self.device.short_addr, 1, cluster_id, attr_id, value, data_type, 0
            )

    def _emit_sensor_report(self):
        self._report_count += 1
        phase = self._report_count % 8
        temperature = self.temperature + ((phase - 3) * 0.05)
        humidity = self.humidity + ((phase % 5) - 2) * 0.2

        # ZCL types: 0x20 uint8, 0x21 uint16, 0x29 int16.
        self._emit_attribute(0x0402, 0x0000, int(temperature * 100), 0x29)
        self._emit_attribute(0x0405, 0x0000, int(humidity * 100), 0x21)
        self._emit_attribute(0x0001, 0x0021, self.battery_percent * 2, 0x20)
        self._emit_attribute(0x0001, 0x0020, int(self.battery_voltage * 10), 0x20)

    def save_registry(self, force=True):
        pass

    def load_registry(self):
        return True

    def list_devices(self):
        return [
            type('DynamicObject', (object,), {
                "short_addr": 30114,
                "state": {(1, 33): 160, (1029, 0): 5120, (1, 32): 28, (1026, 0): 2440},
                "features": {'humidity', 'temperature'}
            })(),
            type('DynamicObject', (object,), {
                "short_addr": 8805,
                "state": {(1, 33): 160, (1029, 0): 4500, (1, 32): 28, (1026, 0): 2500},
                "features": {'humidity', 'temperature'}
            })(),
        ]
