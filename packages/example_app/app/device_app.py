from time import time, mktime, localtime
from machine import freq, reset, Timer
from sys import platform

from uvoxio.core.queues.event import Event
from uvoxio.core.queues.mqtt_message import MQTTMessage
from uvoxio.core.service import Service, ServiceState

unix_offset = 946684800

def unix_time():
    """Текущее время в Unix Time."""
    return time() + unix_offset


def from_unix(unix_ts):
    """Unix Time -> datetime tuple."""
    return localtime(
        unix_ts - unix_offset
    )


def to_unix(dt):
    """datetime tuple -> Unix Time."""
    return (
            mktime(dt)
            + unix_offset
    )

class APPService(Service):

    SLEEP = 10

    DEPENDS = (
        "WiFiService", "BlinkyService"
    )

    COORDINATOR = True

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.blinky = None

        self.message = MQTTMessage()

        self.event = Event()

        self.mqtt_msg = {
            "uid": "0" * 10,
            "alarm": "off",
            "timestamp": unix_time(),
            "priority": False
        }

        self.check = False

        self._test = 0

    def parameter_init(self):
        """Инициализация параметров времени выполнения."""

        parameters = {
            'IP-address': "",
            'Version': self.config.get("version"),
            'Platform': platform,
            "Chip Frequency": f"{freq() // 1_000_000}MHz",
            "WiFi connection": False,
            "WiFi rssi": 0,
            "WiFi scan": self.wifi_scan_handler,
            "WiFi connect": self.wifi_connect_handler,
            "MQTT connection": False,
            "Radar version": "",
            "Radar serial": "",
            "Radar distance": 0,
            "distance": 0,
            "card_uid": None,
            "card_time": 0,
            "card_hold": 0,
            "Profiler report": None,
            "serve": None,
            "alarm": False,
            "alarm_time": 0
        }

        self._parameters_set(parameters)

    def _parameters_set(self, parameters: dict):
        for key, value in parameters.items():
            if not self.params.exists(key):
                self.params.set(key, value)

    def create_mqtt_msg(self, uid, alarm, priority):
        self.mqtt_msg["uid"] = uid
        self.mqtt_msg["alarm"] = alarm
        self.mqtt_msg["timestamp"] = unix_time()
        self.mqtt_msg["priority"] = priority
        return self.mqtt_msg

    async def check_initialize(self):
        """Проверка инициализации при запуске."""
        if self.debug: print('Init check: start.')
        for k in ['Radar distance', 'distance']:
            if not self.params.get(k):
                if self.debug: print('Init error:', k)
                # reset()
                pass
        if self.debug: print('Init check: OK.')
        profiler_reset = self.profiler.reset()
        if self.debug: print('Status reset profiler report: ', profiler_reset)
        return True

    async def initialize(self):

        self.blinky = self.service("BlinkyService")
        self.parameter_init()

        return True

    async def wifi_scan_handler(self, ssid=None, password=None):

        return sorted(ssid.decode('utf-8') for ssid, *_ in await self.service("WiFiService").scan())

    async def wifi_connect_handler(self, ssid, password=None):

        # Если новое соединение не успешно, подключаемся к старому соединению.
        if not await self.service("WiFiService").connect(ssid, password):
            await self.service("WiFiService").connect()
            return False
        else:
            # Нужно сохранить данные нового соединения.
            self.settings.set("STA_SSID", ssid)
            self.settings.set("STA_PASSWORD", password)
            return True

    async def step(self):

        if not self.check and self.uptime >= self.config.get("check"):

            self.check = await self.check_initialize()

        # Для сброса прочитанной карты.
        if self.params.get("card_time") and time() - self.params.get("card_time") >= 2:
            self.params.set("card_uid", None)
            self.params.set("card_time", 0)
            self.params.set("card_hold", 0)
            self.blinky.disable("card_reader")
            self.blinky.disable("alarm_toggle")
            self.blinky.disable("card_not_found")

        # Переключение снятие/постановки режима охраны.
        if self.params.get("card_uid"):
            if self.params.get("card_uid") in self.settings.get("KEYS"):

                # Alarm off.
                if self.params.get("alarm") and time() - self.params.get("alarm_time") >= 30:
                    self.params.set("alarm", False)
                    self.blinky.enable("alarm_toggle")
                    self.message.set(
                        "device/card",
                        {"timestamp": time() + 946684800, "card": self.params.get("card_uid"), "type": "off"},
                        retain=False,
                        qos=1,
                        priority=True
                    )
                    await self.service("MQTTService").push(self.message)
                    print("Alarm OFF")

                # Alarm on.
                if not self.params.get("alarm") and time() - self.params.get("card_hold") >= 5:
                    self.params.set("alarm", True)
                    self.params.set("alarm_time", time())
                    self.blinky.enable("alarm_toggle")
                    self.message.set(
                        "device/card",
                        {"timestamp": time() + 946684800, "card": self.params.get("card_uid"), "type": "on"},
                        retain=False,
                        qos=1,
                        priority=True
                    )
                    await self.service("MQTTService").push(self.message)
                    print("Alarm ON", time() - self.params.get("card_hold"))

                self.blinky.enable("card_reader")

            elif time() - self.params.get("card_hold") <= 1:
                self.blinky.enable("card_not_found")

        # Обработка событий.
        if self.bus.pop(self.event):

            event_id = self.event.id
            data = self.event.data

            if event_id == self.bus.EVT_SECURITY_PASSWORD:
                self.service("HTTPService").auth.upd_password(data)
                print("EVT_SECURITY_PASSWORD:", data)

            if event_id == self.bus.EVT_CARD_IN:
                if self.debug: print("CARD:", data)
                if self.params.get("card_uid") != data:
                    self.params.set("card_hold", time())
                self.params.set("card_uid", data)
                self.params.set("card_time", time())

            if event_id == self.bus.EVT_WIFI_CONNECT:

                self.params.set("WiFi connection", data)

                self.service("MQTTService").network_status(data)

                self.params.set("MQTT connection", not self.service("MQTTService").is_conn_issue())

                if data:
                    if self.service("MQTTService").is_conn_issue():
                        self.blinky.enable("mqtt_issue")
                    else:
                        self.blinky.disable("mqtt_issue")

                    self.blinky.enable("wifi_connect")

                    self.blinky.disable("wifi_at_mode")

                    if self.service("NtpService").state == ServiceState.PAUSED:
                        self.service("NtpService").resume()

                else:
                    self.blinky.enable("wifi_at_mode")
                    self.blinky.disable("wifi_connect")

                    if self.service("NtpService").state == ServiceState.RUNNING:
                        self.service("NtpService").pause()

                print("WIFI CONNECTED", data)

            if event_id == self.bus.EVT_WIFI_RSSI:
                self.params.set("WiFi rssi", data)

            if event_id == self.bus.EVT_IP:
                self.params.set('IP-address', data)
                print("IP", data)

            if event_id == self.bus.EVT_RUNTIME_DISTANCE:
                self.params.set('distance', data)

            # Запись дистанции обнаружения в память радара LD2402.
            if event_id == self.bus.EVT_SET_RADAR_DISTANCE:
                try:
                    if await self.service("RadarService").set_distance(data):
                        self.params.set('Radar distance', data)
                except Exception as e:
                    print(e)

            if event_id == self.bus.EVT_RADAR_VERSION:
                self.params.set('Radar version', data)
            if event_id == self.bus.EVT_RADAR_SERIAL:
                self.params.set('Radar serial', data)
            if event_id == self.bus.EVT_RADAR_DISTANCE:
                self.params.set('Radar distance', data)

            if event_id == self.bus.EVT_PROFILER_REPORT:
                self.params.set("Profiler report", data)

            if event_id == self.bus.EVT_MQTT_IN:
                topic, payload, retained, qos = data
                print("MQTT", topic, payload, retained, qos)

            if event_id == self.bus.EVT_MQTT_CONNECTED:
                print("MQTT connected")

            if event_id == self.bus.EVT_MQTT_DISCONNECTED:
                print("MQTT disconnected")

            if event_id == self.bus.EVT_MQTT_PUBLISH_PID:
                print("MQTT publish PID: ", data)

            if event_id == self.bus.EVT_MQTT_PUBLISH_STATUS:

                if data[1] == 1:
                    self.service("WiFiService").ping_update()
                print("MQTT publish status: ", data)

            if event_id == self.bus.EVT_SET_SETTINGS:
                if type(data) is dict:
                    mqtt_reconnect = False
                    for elem in ['mqtt_server',
                                 'mqtt_port',
                                 'mqtt_password',
                                 'mqtt_username',
                                 'mqtt_keepalive']:
                        if (data.get(elem) is not None and
                                self.settings.set(elem, data.get(elem))):
                            mqtt_reconnect = True
                    if mqtt_reconnect:
                        await self.service("MQTTService").reload_config()


        if self._test >= 10000:
            self.message.set(
                "device/ping",
                {"timestamp": time() + 946684800, "ping": True, "queue": 0},
                retain=False,
                qos=1
            )
            await self.service("MQTTService").push(self.message)

            self._test = 0

            self.params.set("Profiler report", self.profiler.report())


        self._test += self.SLEEP
