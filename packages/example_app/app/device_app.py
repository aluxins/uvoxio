from time import time, mktime, localtime, ticks_ms, ticks_diff
from machine import freq
from sys import platform

from uvoxio.core.queues.messages.event import Event
from uvoxio.core.queues.messages.message import Message
from uvoxio.core.queues.messages.zigbee_attributes import ZigbeeAttributes
from uvoxio.core.queues.messages.mqtt_message import MQTTMessage
from uvoxio.core.service import Service, ServiceState


class APPService(Service):

    SLEEP = 10

    DEPENDS = [
        "WiFiService",
        "BlinkyService",
        "WebService",
        "MQTTService",
        "NtpService",
    ]

    COORDINATOR = True

    UNIX_OFFSET = 946684800
    PING_INTERVAL = 60_000

    MQTT_SETTINGS = (
        "mqtt_server",
        "mqtt_port",
        "mqtt_password",
        "mqtt_username",
        "mqtt_keepalive",
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.wifi_service = None
        self.blinky = None
        self.web_service = None
        self.mqtt_service = None
        self.ntp_service = None
        self.zigbee = None

        self.event = Event()
        self.mqtt_message = MQTTMessage()

        self._mqtt_payload = {
            "timestamp": 0,
            "data": None,
        }
        self._ping_data = {"uptime": 0}
        self._zigbee_data = None

        self.zigbee_msg = None
        self.zigbee_attributes = None

        self._device_id = "device"
        self._last_ping = ticks_ms()
        self.check = False

        self.parameter_init()

    async def initialize(self):
        self.wifi_service = self.service("WiFiService")
        self.blinky = self.service("BlinkyService")
        self.web_service = self.service("WebService")
        self.mqtt_service = self.service("MQTTService")
        self.ntp_service = self.service("NtpService")
        self.zigbee = self.service("ZigbeeService")

        if self.zigbee:
            self.zigbee_msg = Message()
            self.zigbee_attributes = ZigbeeAttributes()
            self._zigbee_data = {
                "ep": None,
                "attr": None,
                "cluster": None,
                "src": None,
                "value": None,
            }
            self.parameter_init_zigbee()

        return True

    def parameter_init(self):
        parameters = {
            "IP-address": "",
            "Version": self.config.get("version"),
            "Platform": platform,
            "Chip Frequency": "%dMHz" % (freq() // 1_000_000),
            "WiFi connection": False,
            "WiFi rssi": 0,
            "WiFi scan": self.wifi_scan_handler,
            "WiFi connect": self.wifi_connect_handler,
            "MQTT connection": False,
            "Profiler report": None,
            "serve": None,
        }
        self._parameters_set(parameters)

    def parameter_init_zigbee(self):
        self._parameters_set({
            "Zigbee Signal": self.zigbee.get_signals_info,
            "Zigbee Devices": self.zigbee.get_list_devices,
        })

    def _parameters_set(self, parameters):
        for key, value in parameters.items():
            self.params.set(key, value)

    async def check_initialize(self):
        if self.debug:
            print("Init check: start.")

        for key in ("Version", "Platform"):
            if not self.params.get(key) and self.debug:
                print("Init error:", key)

        profiler_reset = self.profiler.reset()

        if self.debug:
            print("Status reset profiler report:", profiler_reset)
            print("Init check: OK.")

        return True

    async def mqtt_push(self, topic, data, retain=False, qos=1):
        if self.mqtt_service is None:
            return False

        self._mqtt_payload["timestamp"] = self.unix_time()
        self._mqtt_payload["data"] = data

        self.mqtt_message.set(
            topic=self._device_id + "/" + topic,
            payload=self._mqtt_payload,
            retain=retain,
            qos=qos,
        )

        return await self.mqtt_service.push(self.mqtt_message)

    async def wifi_scan_handler(self):
        wifi = self.service("WiFiService")

        if wifi is None or not wifi.ready:
            return []

        networks = await wifi.scan()
        return sorted(item[0].decode("utf-8") for item in networks)

    async def wifi_connect_handler(self, ssid, password=None):
        if self.wifi_service is None:
            return False

        if not await self.wifi_service.connect(ssid, password):
            await self.wifi_service.connect()
            return False

        self.settings.set("STA_SSID", ssid)
        self.settings.set("STA_PASSWORD", password)
        return True

    async def step(self):
        if not self.check and self.uptime >= self.config.get("check"):
            self.check = await self.check_initialize()

        if self.bus.pop(self.event):
            await self._handle_event(self.event.id, self.event.data)

        await self._handle_zigbee()

        if ticks_diff(ticks_ms(), self._last_ping) >= self.PING_INTERVAL:
            await self._publish_ping()

    async def _handle_event(self, event_id, data):
        if event_id == self.bus.EVT_SECURITY_PASSWORD:
            if self.web_service:
                self.web_service.auth.upd_password(data)
            print("EVT_SECURITY_PASSWORD:", data)

        elif event_id == self.bus.EVT_WIFI_CONNECT:
            self._handle_wifi_connection(data)

        elif event_id == self.bus.EVT_WIFI_RSSI:
            self.params.set("WiFi rssi", data)

        elif event_id == self.bus.EVT_IP:
            self.params.set("IP-address", data)
            print("IP", data)

        elif event_id == self.bus.EVT_MQTT_IN:
            topic, payload, retained, qos = data
            print("MQTT", topic, payload, retained, qos)

        elif event_id == self.bus.EVT_MQTT_CONNECTED:
            self._handle_mqtt_connection(data)

        elif event_id == self.bus.EVT_MQTT_PUBLISH_PID:
            print("MQTT publish PID:", data)

        elif event_id == self.bus.EVT_MQTT_PUBLISH_STATUS:
            if data[1] == 1 and self.wifi_service:
                self.wifi_service.ping_update()
            print("MQTT publish status:", data)

        elif event_id == self.bus.EVT_SET_SETTINGS:
            await self._handle_settings(data)

        elif event_id == self.bus.EVT_ZIGBEE_DEVICE_ADDED:
            print("Zigbee device save/update:", data)

    def _handle_wifi_connection(self, connected):
        self.params.set("WiFi connection", connected)

        if self.mqtt_service:
            self.mqtt_service.network_status(connected)

        if connected:
            if self.blinky:
                self.blinky.enable("wifi_connect")
                self.blinky.disable("wifi_at_mode")

            if self.ntp_service and self.ntp_service.state == ServiceState.PAUSED:
                self.ntp_service.resume()
        else:
            if self.blinky:
                self.blinky.enable("wifi_at_mode")
                self.blinky.disable("wifi_connect")

            if self.ntp_service and self.ntp_service.state == ServiceState.RUNNING:
                self.ntp_service.pause()

        print("WIFI CONNECTED", connected)

    def _handle_mqtt_connection(self, connected):
        if connected:
            if self.blinky:
                self.blinky.disable("mqtt_issue")
        else:
            if self.blinky:
                self.blinky.enable("mqtt_issue")

        self.params.set("MQTT connection", bool(connected))
        print("MQTT connected", connected)

    async def _handle_settings(self, data):
        if not isinstance(data, dict) or self.mqtt_service is None:
            return

        reconnect = False

        for key in self.MQTT_SETTINGS:
            value = data.get(key)
            if value is not None and self.settings.set(key, value):
                reconnect = True

        if reconnect:
            await self.mqtt_service.reload_config()

    async def _handle_zigbee(self):
        if self.zigbee is None or not self.zigbee.ready:
            return

        """if self.zigbee.queue_device_added_cb.pop(self.zigbee_msg):
            devices = self.params.get("ZigBee Devices")
            address = self.zigbee_msg.data.get("Short address:")
            devices[address] = self.zigbee_msg
            print("Zigbee device added", self.zigbee_msg)"""

        if self.zigbee.queue_attribute_cb.pop(self.zigbee_attributes):
            data = self._zigbee_data
            attributes = self.zigbee_attributes

            data["ep"] = attributes.ep
            data["attr"] = attributes.attr
            data["cluster"] = attributes.cluster
            data["src"] = attributes.src
            data["value"] = attributes.value

            await self.mqtt_push("zigbee", data)

    async def _publish_ping(self):
        self._ping_data["uptime"] = self.health.report()["uptime"]

        await self.mqtt_push("ping", self._ping_data)

        self.params.set("Profiler report", self.profiler.report())
        self._last_ping = ticks_ms()

        if self.zigbee:
            print(self.params.get("ZigBee Devices"))

    @staticmethod
    def unix_time():
        return time() + APPService.UNIX_OFFSET

    @staticmethod
    def from_unix(unix_ts):
        return localtime(unix_ts - APPService.UNIX_OFFSET)

    @staticmethod
    def to_unix(dt):
        return mktime(dt) + APPService.UNIX_OFFSET
