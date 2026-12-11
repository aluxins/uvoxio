import ujson

from uvoxio.core.queues.messages.event import Event
from uvoxio.core.service import Service
from uvoxio.lib.mqtt_async import MQTTAsync
from uvoxio.core.queues.mqtt_queue import MQTTQueue


class MQTTService(Service):

    SLEEP = 200

    DEPENDS = (
        "WiFiService",
    )

    def __init__(self, **kwargs):

        super().__init__(**kwargs)

        self._event = Event()

        normal_capacity = int(self.config.get("queue_normal_limit", 50))
        priority_capacity = int(self.config.get("queue_priority_limit", 10))
        normal_spill_batch = int(self.config.get("queue_normal_spill_batch", int(normal_capacity / 2)))
        priority_spill_batch = int(self.config.get("queue_priority_spill_batch", int(priority_capacity / 2)))

        self.queue = MQTTQueue(
            normal_capacity,
            priority_capacity,
            normal_spill_batch,
            priority_spill_batch
        )

        self._mqtt = MQTTAsync(
            self._mqtt_config(),
            self.queue,
            self.on_message,
            self.config.get("subs", []),
            self.publish_pid,
            self.publish_status,
            debug=self.debug
        )

        self._connection_state = None

    def _mqtt_config(self):
        return {
            "client_id":        self.config.get("client_id", "Uvoxio"),
            "server":           self.settings.get("mqtt_server", "192.168.0.1"),
            "port":             int(self.settings.get("mqtt_port", 1883)),
            "user":             self.settings.get("mqtt_username", ""),
            "password":         self.settings.get("mqtt_password", ""),
            "keepalive":        int(self.settings.get("mqtt_keepalive", 120)),
            "ssl":              self.config.get("ssl", False),
            "ssl_params":       self.config.get("ssl_params", None),
            "socket_timeout":   self.config.get("socket_timeout", 5),
            "message_timeout":  self.config.get("message_timeout", 10),
        }

    async def initialize(self):

        try:
            await self._mqtt.start()
            return True
        except Exception as e:
            if self.debug: print("MQTT exception:", e)
            return False

    async def push(self, data):
        # When we have messages with the retain flag set, only one last message with that flag is sent!
        # Когда у нас есть сообщения с установленным флагом сохранения, отправляется только одно последнее
        # сообщение с этим флагом!
        # return: None od PID for QoS==1 (only if the message is sent immediately, otherwise it returns None)
        status = await self._mqtt.publish(data)
        if self.debug: print("MQTT:", data, "Status:", status)
        if self.debug: print("MQTT service queue:", self._mqtt.queue)
        if self.debug: print("MQTT client queue stat:", len(self._mqtt.client.msg_to_send),
                             len(self._mqtt.client.sub_to_send),
                             len(self._mqtt.client.msg_to_confirm), len(self._mqtt.client.sub_to_confirm))

        return status

    async def shutdown(self):

        await self._mqtt.stop()

    async def reload_config(self):

        self._mqtt.reload_config(self._mqtt_config())
        self._mqtt.reconnect()

    def network_status(self, status: bool):
        """
        Sets the network state.
        """

        self._mqtt.network_status(status)

    def is_conn_issue(self):

        return self._mqtt.is_conn_issue()

    async def step(self):

        state = not self._mqtt.is_conn_issue()
        if state != self._connection_state:
            self._send_event(self.bus.EVT_MQTT_CONNECTED, state)
            self._connection_state = state


    def _send_event(self, event, data):
        if self.bus is not None:
            self.bus.push(event, data)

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
        """
        Function called the status of a previously sent message.
        """

        self.bus.push(
            self.bus.EVT_MQTT_PUBLISH_STATUS,
            (
                pid,
                stat
            )
        )

    def publish_pid(self, pid):
        """
        Function called the value of the send message PID.
        """

        self.bus.push(
            self.bus.EVT_MQTT_PUBLISH_PID, pid
        )
