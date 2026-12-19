import time

from uvoxio.core.queues.messages.message import Message
from uvoxio.core.queues.messages.zigbee_attributes import ZigbeeAttributes
from uvoxio.core.queues.queue_ram import QueueRAM
from uvoxio.core.service import Service
from uvoxio.core.helpers import print_heap

MODULE_ZIGBEE_AVAILABLE = True
try:
    import uzigbee
except ImportError:
    try:
        import devtools.uzigbee_mock as uzigbee
        print("An emulator was loaded for the Zigbee API in developer mode.")
    except ImportError:
        MODULE_ZIGBEE_AVAILABLE = False


class ZigbeeService(Service):
    """
    Zigbee coordinator service.

    STARTUP_HEAVY tells Supervisor to wait for heap stabilization after
    coordinator.start() has returned and the service entered RUNNING.
    """

    DEPENDS = ["WiFiService"]

    SLEEP = 50
    STARTUP_HEAVY = True

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.coordinator = None
        self._permit_open = False
        self._next_permit_try = 0

        self._permit_join_startup = self.config.get("permit_join_startup", True)
        self._permit_duration = self.config.get("permit_join_duration_s", 255)
        self._permit_auto_discover = self.config.get("permit_join_auto_discover", True)

        self.queue_signal_cb = None
        self.queue_attribute_cb = None

        self._message_signal_cb = Message()
        self._message_attribute_cb = ZigbeeAttributes()

        self._list_devices = {}

        if self.debug:
            print_heap("START init ZigbeeService")

    async def initialize(self):
        if not MODULE_ZIGBEE_AVAILABLE:
            if self.debug:
                print("ZigbeeService: uzigbee module not imported.")
            return False

        if self.coordinator is None:
            self.coordinator = uzigbee.Coordinator(
                persistence_path="zigbee_devices.json",
                network_mode="guided",
                auto_channel_scan_wifi=False,
                auto_channel_preferred=(15, 20, 25, 11),
                auto_channel_blacklist=(26,),
                auto_discovery=True,
                strict_discovery=False,
                include_power_desc=False,
                fallback_without_power_desc=True,
                opportunistic_last_joined_scan=True,
                discover_timeout_ms=5000,
                discover_poll_ms=200,
                join_debounce_ms=900,
                discovery_retry_max=12,
                discovery_retry_base_ms=500,
                discovery_retry_max_backoff_ms=8000,
            )

        if self.debug:
            print_heap("AFTER create uzigbee.Coordinator()")

        # Creating queues.
        self.queue_signal_cb = QueueRAM(Message, circular=True)
        self.queue_attribute_cb = QueueRAM(ZigbeeAttributes, circular=True)

        self.coordinator.on_signal(self._signal_cb)
        self.coordinator.on_attribute(self._attribute_cb)
        self.coordinator.on_device_added(self._on_device_added)
        self.coordinator.on_device_updated(self._on_device_updated)

        if self.debug:
            print_heap("BEFORE ZIGBEE START")

        try:
            self.coordinator.start(form_network=True)
        except Exception as exc:
            print("Zigbee start failed:", repr(exc))
            if self.debug:
                print_heap("AFTER ZIGBEE START ERROR")
            return False

        if self.debug:
            print_heap("AFTER ZIGBEE START")

        # Restore the device registry.
        try:
            result = self.coordinator.load_registry()
            if self.debug:
                print("Zigbee registry restored:", result)

        except OSError:
            if self.debug:
                print("Zigbee: No saved registry")

        return True

    async def step(self):

        if not self._permit_open and self._permit_join_startup:
            now = time.ticks_ms()

            if time.ticks_diff(now, self._next_permit_try) >= 0:

                if not self.enable_join():
                    self._next_permit_try = time.ticks_add(now, 1000)

        try:
            self.coordinator.process_pending_discovery(max_items=4)

        except Exception as exc:
            if self.debug:
                print("Discovery error:", exc)

    def enable_join(self, duration_s=None):
        """
        Enable Zigbee network joining.

        Args:
            duration_s: Permit Join duration in seconds.
                        None means use configured duration.

        Returns:
            bool: True if request was accepted by coordinator.
        """

        if self.coordinator is None:
            return False

        if duration_s is None:
            duration_s = self._permit_duration

        try:
            self.coordinator.permit_join(duration_s, auto_discover=self._permit_auto_discover)

            self._permit_open = True
            self._next_permit_try = 0

            if self.debug:
                print(f"Zigbee Permit Join enabled: {duration_s} seconds")

            return True

        except Exception as exc:
            self._permit_open = False

            if self.debug:
                print("Zigbee Permit Join error:", repr(exc))

            return False

    def _signal_cb(self, signal_id, status):
        """
        Callback for Zigbee stack signals. It is invoked when
        a system event related to Zigbee operation occurs.

        Args:
            signal_id: event identifier
            status: operation result or execution state. Usually, 0 indicates
                success; a negative value indicates an error or a special state

        Returns:

        """
        try:
            name = uzigbee.signal_name(signal_id)
        except Exception:
            name = "unknown"

        data = {
            "SIGNAL:": name,
            "id": int(signal_id),
            "status": int(status)
        }

        self._message_signal_cb.set(data)

        self.queue_signal_cb.push(
            self._message_signal_cb
        )

    def _on_device_added(self, device):
        """
        This callback is invoked when uZigbee adds a discovered
        device to the coordinator device database.

        Args:
            device: {short_addr, features, endpoints}

        Returns:

        """

        self._save_registry(device)

    def _on_device_updated(self, device):

        self._save_registry(device)

    def _save_registry(self, device):

        self.coordinator.save_registry(force=True)

        self.bus.push(self.bus.EVT_ZIGBEE_DEVICE_ADDED, device.short_addr)

        if self.debug:
            print(
                "Zigbee: save device:",
                "short_addr =", device.short_addr,
                "ieee_addr =", device.ieee_addr,
                "features =", device.features
            )

    def _attribute_cb(self, *event):
        """
        Callback for receiving and processing Zigbee device attribute values.

        Args:
            *event:

        Returns:

        """

        if len(event) == 5:
            endpoint, cluster_id, attr_id, value, status = event
            source_short = None

        elif len(event) == 6:
            endpoint, cluster_id, attr_id, value, attr_type, status = event
            source_short = None

        elif len(event) >= 7:
            source_short, endpoint, cluster_id, attr_id, value, attr_type, status = event[:7]

        else:
            print("Unknown attribute event:", event)
            return

        if int(status) != 0:
            print("ATTRIBUTE ERROR:", event)
            return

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

        self.queue_attribute_cb.push(
            self._message_attribute_cb
        )

        self.bus.push(self.bus.EVT_ZIGBEE_ATTRIBUTES, True)

    def get_list_devices(self):

        if self.coordinator:
            for device in self.coordinator.list_devices():
                self._list_devices[device.short_addr] = {
                    "short_addr": device.short_addr,
                    "state": device.state,
                    "features": device.features,
                }

        return self._list_devices

    def get_signals_info(self):

        result = []

        if self.queue_signal_cb:
            for msg in self.queue_signal_cb:
                if msg is not None:
                    result.append(msg.data)

        return result
