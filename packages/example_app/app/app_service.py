from time import time, mktime, localtime, ticks_ms, ticks_diff
from machine import freq
from sys import platform

from uvoxio.core.queues.messages.event import Event
from uvoxio.core.queues.messages.message import Message
from uvoxio.core.queues.messages.zigbee_attributes import ZigbeeAttributes
from uvoxio.core.queues.messages.mqtt_message import MQTTMessage
from uvoxio.core.service import Service, ServiceState
from uvoxio.core.helpers import device_id


class APPService(Service):

    SLEEP = 10

    # Wi-Fi and LED indication are always required by the application.
    DEPENDS = (
        "WiFiService",
        "BlinkyService",
    )

    # The remaining services depend on the selected SystemProfile.
    OPTIONAL_DEPENDS = (
        "WebService",
        "MQTTService",
        "NtpService",
        "ButtonService",
        "ZigbeeService",
    )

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
        self.button_service = None
        self.zigbee = None

        self.event = Event()
        self.mqtt_message = MQTTMessage()

        self._mqtt_payload = {
            "timestamp": 0,
            "data": None,
        }
        self._ping_data = {
            "uptime": 0,
            "ram_percent": 0,
            "flash_free": 0,
            "wifi_rssi": 0,
            "zigbee_devices": 0,
        }

        self._zigbee_data = None

        self.zigbee_msg = None
        self.zigbee_attributes = None

        self._device_id = device_id()
        self._last_ping = ticks_ms()
        self.check = False

        self.parameter_init()

    async def initialize(self):
        self.wifi_service = self.service("WiFiService")
        self.blinky = self.service("BlinkyService")
        self.web_service = self.service("WebService")
        self.mqtt_service = self.service("MQTTService")
        self.ntp_service = self.service("NtpService")
        self.button_service = self.service("ButtonService")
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
            topic="Uvoxio_" + self._device_id + "/" + topic,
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
            await self._handle_mqtt_messages(topic, payload, retained, qos)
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

        elif event_id == self.bus.EVT_PROFILE_REQUEST:
            if self.supervisor.request_profile(data):
                print("Profile change requested:", data)

        elif event_id == self.bus.EVT_BUTTON:
            self._handle_button(data)

    def _handle_button(self, duration_ms):

        switch_ms = self.config.get("button_switch_ms", 3000)

        configuration_ms = self.config.get("button_configuration_ms", 10000)

        if duration_ms >= configuration_ms:
            target = "configuration"

        elif duration_ms >= switch_ms:
            target = "maintenance" if self.supervisor.profile == "normal" else "normal"

        else:
            if self.zigbee:
                self.zigbee.enable_join()

            return

        if target == self.supervisor.profile:
            return

        if self.debug:
            print("Button profile request:", self.supervisor.profile, "->", target)

        self.supervisor.request_profile(target)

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

    async def _handle_mqtt_messages(self, topic, payload, retained, qos):
        """
        Handler for incoming messages from the MQTT broker.

        Profile switching:
            Topic:
                Uvoxio_<DEVICE_ID>/configure
            Payload:
                {
                  "profile": "maintenance" # configuration, normal, maintenance
                }

        Enable Zigbee network joining.
            Topic:
                Uvoxio_<DEVICE_ID>/configure
            Payload:
                {
                  "zigbee_join": 10 # Join duration in seconds.
                }

        """

        if topic == "Uvoxio_" + self._device_id + "/configure":
            # Do not execute commands retained by the broker.
            if retained:
                return

            if not isinstance(payload, dict):
                return

            if "profile" in payload:
                await self._change_system_profile(payload)

            elif "zigbee_join" in payload and self.zigbee:
                self.zigbee.enable_join(payload.get("zigbee_join", 255))

    async def _handle_zigbee(self):
        if self.zigbee is None or not self.zigbee.ready:
            return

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
        health = self.health.report()
        self._ping_data["uptime"] = health.get("uptime", 0)
        self._ping_data["ram_percent"] = health.get("ram_percent", 0)
        self._ping_data["flash_free"] = health.get("flash_free", 0)
        self._ping_data["wifi_rssi"] = health.get("wifi_rssi", 0)

        if self.zigbee:
            list_devices = self.params.get("Zigbee Devices")()
            if isinstance(list_devices, dict):
                self._ping_data["zigbee_devices"] = len(list_devices)

        await self.mqtt_push("ping", self._ping_data)

        self.params.set("Profiler report", self.profiler.report())
        self._last_ping = ticks_ms()

    async def _change_system_profile(self, payload):
            profile = payload.get("profile")

            if profile in (
                    "configuration",
                    "normal",
                    "maintenance",
            ):
                self.bus.push(
                    self.bus.EVT_PROFILE_REQUEST,
                    profile
                )

    @staticmethod
    def unix_time():
        return time() + APPService.UNIX_OFFSET

    @staticmethod
    def from_unix(unix_ts):
        return localtime(unix_ts - APPService.UNIX_OFFSET)

    @staticmethod
    def to_unix(dt):
        return mktime(dt) + APPService.UNIX_OFFSET
