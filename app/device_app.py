from time import time, mktime, localtime
from machine import freq, reset, Timer
from sys import platform
#from lib.sync_time import SyncTime
from core.queues.event import Event
from core.queues.mqtt_message import MQTTMessage
from core.service import Service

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

    CHECK = 60

    def __init__(self, bus_mqtt, device_settings, parameter_buffer, set_distance_handler, version):
        super().__init__()
        self.bus_mqtt = bus_mqtt
        self.blinky = None
        self.device_settings = device_settings
        self.parameter_buffer = parameter_buffer
        self.set_distance_handler = set_distance_handler
        self.version = version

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
        self.parameter_buffer.set('IP-address', "")
        self.parameter_buffer.set('Version', self.version)
        self.parameter_buffer.set('Platform', platform)
        self.parameter_buffer.set("Chip Frequency", f"{freq() // 1_000_000}MHz")
        self.parameter_buffer.set("WiFi connected", False)
        self.parameter_buffer.set("Radar version", "")
        self.parameter_buffer.set("Radar serial", "")
        self.parameter_buffer.set("Radar distance", 0)
        self.parameter_buffer.set("distance", 0)
        self.parameter_buffer.set("card_uid", None)
        self.parameter_buffer.set("card_time", 0)
        self.parameter_buffer.set("card_hold", 0)
        self.parameter_buffer.set("Profiler report", None)
        self.parameter_buffer.set("SSE status", 30)
        self.parameter_buffer.set("SSE profiler", 180)
        self.parameter_buffer.set("serve", None)
        self.parameter_buffer.set("alarm", False)
        self.parameter_buffer.set("alarm_time", 0)

    def create_mqtt_msg(self, uid, alarm, priority):
        self.mqtt_msg["uid"] = uid
        self.mqtt_msg["alarm"] = alarm
        self.mqtt_msg["timestamp"] = unix_time()
        self.mqtt_msg["priority"] = priority
        return self.mqtt_msg

    async def initialize_check(self):
        """Проверка инициализации при запуске."""
        if self.debug: print('Init check: start.')
        for k in ['Radar distance', 'distance']:
            if not self.parameter_buffer.get(k):
                if self.debug: print('Init error:', k)
                # reset()
                pass
        if self.debug: print('Init check: OK.')
        profiler_reset = self.profiler.reset()
        if self.debug: print('Status reset profiler report: ', profiler_reset)
        return True

    async def initialize(self):
        sync_time = None
        self.blinky = self.service("BlinkyService")
        self.parameter_init()

    async def step(self):

        if not self.check and self.uptime >= self.CHECK:

            self.check = await self.initialize_check()

        # Для сброса прочитанной карты.
        if self.parameter_buffer.get("card_time") and time() - self.parameter_buffer.get("card_time") >= 2:
            self.parameter_buffer.set("card_uid", None)
            self.parameter_buffer.set("card_time", 0)
            self.parameter_buffer.set("card_hold", 0)
            self.blinky.disable("card_reader")
            self.blinky.disable("alarm_toggle")
            self.blinky.disable("card_not_found")

        # Переключение снятие/постановки режима охраны.
        if self.parameter_buffer.get("card_uid"):
            if self.parameter_buffer.get("card_uid") in self.device_settings.get("KEYS"):

                # Alarm off.
                if self.parameter_buffer.get("alarm") and time() - self.parameter_buffer.get("alarm_time") >= 30:
                    self.parameter_buffer.set("alarm", False)
                    self.blinky.enable("alarm_toggle")
                    self.message.set(
                        "device/card",
                        {"timestamp": time() + 946684800, "card": self.parameter_buffer.get("card_uid"), "type": "off"},
                        retain=False,
                        qos=1,
                        priority=True
                    )
                    self.bus_mqtt.push(self.bus_mqtt.EVT_MQTT_PUBLISH, self.message)
                    print("Alarm OFF")

                # Alarm on.
                if not self.parameter_buffer.get("alarm") and time() - self.parameter_buffer.get("card_hold") >= 5:
                    self.parameter_buffer.set("alarm", True)
                    self.parameter_buffer.set("alarm_time", time())
                    self.blinky.enable("alarm_toggle")
                    self.message.set(
                        "device/card",
                        {"timestamp": time() + 946684800, "card": self.parameter_buffer.get("card_uid"), "type": "on"},
                        retain=False,
                        qos=1,
                        priority=True
                    )
                    self.bus_mqtt.push(self.bus_mqtt.EVT_MQTT_PUBLISH, self.message)
                    print("Alarm ON", time() - self.parameter_buffer.get("card_hold"))

                self.blinky.enable("card_reader")

            elif time() - self.parameter_buffer.get("card_hold") <= 1:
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
                if self.parameter_buffer.get("card_uid") != data:
                    self.parameter_buffer.set("card_hold", time())
                self.parameter_buffer.set("card_uid", data)
                self.parameter_buffer.set("card_time", time())

            if event_id == self.bus.EVT_WIFI_CONNECT:
                if data:
                    self.blinky.enable("wifi_connect")
                    self.blinky.disable("wifi_at_mode")
                    # Initial time synchronization
                    # if not sync_time.status:
                    #    sync_time.run_sync()
                else:
                    self.blinky.enable("wifi_at_mode")
                    self.blinky.disable("wifi_connect")

                self.parameter_buffer.set("WiFi connected", data)
                print("WIFI CONNECTED", data)
                # print("Current time", localtime())
                # print("Current time", SyncTime.local_time(5 * 3600))

            if event_id == self.bus.EVT_IP:
                self.parameter_buffer.set('IP-address', data)
                print("IP", data)

            if event_id == self.bus.EVT_RUNTIME_DISTANCE:
                self.parameter_buffer.set('distance', data)

            if event_id == self.bus.EVT_SET_RADAR_DISTANCE:
                self.parameter_buffer.set('Radar distance', await self.set_distance_handler(data))

            if event_id == self.bus.EVT_RADAR_VERSION:
                self.parameter_buffer.set('Radar version', data)
            if event_id == self.bus.EVT_RADAR_SERIAL:
                self.parameter_buffer.set('Radar serial', data)
            if event_id == self.bus.EVT_RADAR_DISTANCE:
                self.parameter_buffer.set('Radar distance', data)

            if event_id == self.bus.EVT_PROFILER_REPORT:
                self.parameter_buffer.set("Profiler report", data)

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

        if self._test >= 10000:
            self.message.set(
                "device/ping",
                {"timestamp": time() + 946684800, "ping": True, "queue": 0},
                retain=False,
                qos=1
            )
            self.bus_mqtt.push(self.bus_mqtt.EVT_MQTT_PUBLISH, self.message)

            self._test = 0


        self._test += self.SLEEP
