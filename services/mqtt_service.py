from core.queues.event import Event
from core.service import Service
from lib.mqtt_async import MQTTAsync
import ujson
from core.queues.mqtt_queue import MQTTQueue

class MQTTService(Service):

    NAME = "mqtt"

    SLEEP = 200

    DEPENDS = (
        "wifi",
    )

    def __init__(self, mqtt_config, bus_mqtt, wifi):
        super().__init__()
        self.mqtt_config = mqtt_config
        self.bus_mqtt = bus_mqtt
        self.wifi = wifi
        self._mqtt = None
        self._event = Event()

        normal_capacity = int(self.mqtt_config.get("queue_normal_limit", 50))
        priority_capacity = int(self.mqtt_config.get("queue_priority_limit", 10))
        normal_spill_batch = int(self.mqtt_config.get("queue_normal_spill_batch", int(normal_capacity / 2)))
        priority_spill_batch = int(self.mqtt_config.get("queue_priority_spill_batch", int(priority_capacity / 2)))

        self.queue = MQTTQueue(
            normal_capacity,
            priority_capacity,
            normal_spill_batch,
            priority_spill_batch
        )

    async def initialize(self):

        self._mqtt = MQTTAsync(self.mqtt_config, self.queue, self.on_message, self.publish_pid, self.publish_status, debug=False)
        await self._mqtt.start()

    async def shutdown(self):

        await self._mqtt.stop()

    async def step(self):

        # Обработка событий.
        if self.bus_mqtt.pop(self._event):

            event_id = self._event.id
            data = self._event.data

            if event_id == self.bus_mqtt.EVT_MQTT_PUBLISH:
                # When we have messages with the retain flag set, only one last message with that flag is sent!
                # Когда у нас есть сообщения с установленным флагом сохранения, отправляется только одно последнее
                # сообщение с этим флагом!
                # return: None od PID for QoS==1 (only if the message is sent immediately, otherwise it returns None)
                status = await self._mqtt.publish(data)
                if self.debug: print("MQTT:", data, "Status:", status)
                if self.debug: print("MQTT service queue:", self._mqtt.queue)
                if self.debug: print("MQTT client queue stat:", len(self._mqtt.client.msg_to_send), len(self._mqtt.client.sub_to_send),
                                     len(self._mqtt.client.msg_to_confirm), len(self._mqtt.client.sub_to_confirm))

    def on_message(self, topic, msg, retained, qos):
        """
        Message handler function for MQTT service.
        """
        topic = topic.decode()
        msg = msg.decode()

        try:
            msg = ujson.loads(msg)
        except:
            pass

        self.bus.push(
            self.bus.EVT_MQTT_IN,
            (
                topic,
                msg,
                retained,
                qos
            )
        )

    def publish_status(self, pid, stat):
        self.bus.push(
            self.bus.EVT_MQTT_PUBLISH_STATUS,
            (
                pid,
                stat
            )
        )

    def publish_pid(self, pid):
        self.bus.push(
            self.bus.EVT_MQTT_PUBLISH_PID, pid
        )
