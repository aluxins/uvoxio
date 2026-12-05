import time
from uvoxio.core.service import Service
from uvoxio.core.helpers import print_heap

try:
    import uzigbee
except ImportError:
    import devtools.uzigbee_mock as uzigbee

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

        if self.debug:
            print_heap("START init ZigbeeService")

    async def initialize(self):
        if self.coordinator is None:
            self.coordinator = uzigbee.Coordinator(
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

        self.coordinator.on_signal(self._signal_cb)
        self.coordinator.on_attribute(self._attribute_cb)
        self.coordinator.on_device_added(self._device_added_cb)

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
        return True

    async def step(self):
        now = time.ticks_ms()

        if not self._permit_open and time.ticks_diff(now, self._next_permit_try) >= 0:
            try:
                self.coordinator.permit_join(255, auto_discover=True)
                self._permit_open = True
                if self.debug:
                    print("Permit Join enabled for 255 seconds")
            except Exception as exc:
                if self.debug:
                    print("Permit Join retry:", exc)
                self._next_permit_try = time.ticks_add(now, 1000)

        try:
            self.coordinator.process_pending_discovery(max_items=4)
        except Exception as exc:
            if self.debug:
                print("Discovery error:", exc)

    def _signal_cb(self, signal_id, status):
        """
        Это callback для сигналов Zigbee-стека. Он вызывается, когда происходит какое-либо системное событие, связанное с работой Zigbee.

        Args:
            signal_id: идентификатор события.
            status: результат операции или состояние её выполнения. Обычно 0 означает
                успешное завершение, отрицательное значение — ошибку или особое состояние.

        Returns:

        """
        try:
            name = uzigbee.signal_name(signal_id)
        except Exception:
            name = "unknown"

        print(
            "SIGNAL:",
            name,
            "id=0x%02x" % int(signal_id),
            "status=%d" % int(status)
        )

    def _device_added_cb(self, device):
        """
        Этот callback вызывается, когда uZigbee добавляет обнаруженное устройство в свою базу устройств координатора.

        Args:
            device: {short_addr, features, endpoints}

        Returns:

        """
        print("\nDEVICE ADDED")
        print("  Short address:", "0x%04x" % (device.short_addr & 0xFFFF))
        print("  Features:", sorted(tuple(device.features)))
        print("  Endpoints:", device.endpoints())

    def _attribute_cb(self, *event):
        """
        Это callback для получения и обработки значений атрибутов Zigbee-устройств.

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

        print(
            "ATTRIBUTE:",
            "src=%s" % (
                "unknown" if source_short is None
                else "0x%04x" % (int(source_short) & 0xFFFF)
            ),
            "ep=%d" % int(endpoint),
            "cluster=0x%04x" % int(cluster_id),
            "attr=0x%04x" % int(attr_id),
            "value=%s" % str(value)
        )
