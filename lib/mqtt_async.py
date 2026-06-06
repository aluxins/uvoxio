from lib.robust2.robust2 import MQTTClient
import uasyncio as asyncio
import ujson
import os

class MQTTAsync:
    def __init__(self, config, event_bus, debug=False):
        self.config = config
        self.event_bus = event_bus
        self._debug = debug

        self.client = None

        # RAM очередь
        self.queue = []
        self.queue_limit = config.get("queue_limit", 50)

        # Flash очередь (опционально)
        self.queue_file = config.get("queue_file", None)

        self.flush_batch = 5

    # ------------------------
    # INIT
    # ------------------------

    def _create_client(self):
        return MQTTClient(
            client_id=self.config["client_id"],
            server=self.config["host"],
            port=self.config.get("port", 1883),
            user=self.config.get("user"),
            password=self.config.get("password"),
            keepalive=30,
        )

    # ------------------------
    # MESSAGE HANDLER
    # ------------------------

    def _on_message(self, topic, msg, retained, qos):
        topic = topic.decode()
        msg = msg.decode()

        try:
            msg = ujson.loads(msg)
        except:
            pass

        self.event_bus.push(self.event_bus.EVT_MQTT_IN, {
            "topic": topic,
            "payload": msg,
            "retained": retained,
            "qos": qos
        })

    # ------------------------
    # CONNECT
    # ------------------------

    async def start(self):
        self.client = self._create_client()

        # подписка на callback
        self.client.set_callback(self._on_message)

        # подключение (robust2 сам держит reconnect)
        self.client.connect()

        # подписки
        for topic, qos in self.config.get("subs", []):
            self.client.subscribe(topic, qos)

        self.event_bus.push("EVT_MQTT_CONNECTED", True)
        if self._debug: print("MQTT started")

        # запускаем фоновые задачи

        asyncio.create_task(self._publisher_loop())
        if self._debug: print("MQTT flash_flush_loop started")
        asyncio.create_task(self._flash_flush_loop())
        if self._debug: print("MQTT run")



    # ------------------------
    # PUBLISH
    # ------------------------

    async def publish(self, topic, payload, retain=False, qos=0):
        topic, payload = self._prepare(topic, payload)

        if self.client.is_conn_issue():
            if self._debug: print("MQTT УПАЛ")
            # сеть упала → в очередь
            self._enqueue(topic, payload, retain, qos)
            if self._debug: print("В ОЧЕРЕДИ", len(self.queue))
            return False

        return self.client.publish(topic, payload, retain=retain, qos=qos)



    # ------------------------
    # QUEUE
    # ------------------------

    def _prepare(self, topic, payload):
        if isinstance(payload, (dict, list)):
            payload = ujson.dumps(payload)

        if isinstance(payload, str):
            payload = payload.encode()

        if isinstance(topic, str):
            topic = topic.encode()

        return topic, payload

    def _enqueue(self, topic, payload, retain, qos):
        if len(self.queue) >= self.queue_limit:
            self._spill_to_flash()

        self.queue.append((topic, payload, retain, qos))

    # ------------------------
    # RAM → MQTT
    # ------------------------

    async def _publisher_loop(self):
        while True:
            if not self.queue:
                await asyncio.sleep_ms(200)
                continue

            sent = 0

            while self.queue and sent < self.flush_batch:
                if self.client.is_conn_issue():
                    # если снова ошибка — выходим
                    break

                topic, payload, retain, qos = self.queue[0]
                self.client.publish(topic, payload, retain=retain, qos=qos)
                self.queue.pop(0)
                sent += 1


            await asyncio.sleep_ms(50)

    # ------------------------
    # FLASH SUPPORT
    # ------------------------

    def _spill_to_flash(self):
        if not self.queue_file:
            # fallback: просто удаляем старые в очереди.
            self.queue.pop(0)
            return

        try:
            with open(self.queue_file, "a") as f:
                for topic, payload, retain, qos in self.queue:
                    f.write(ujson.dumps({
                        "t": topic.decode(),
                        "p": payload.decode(),
                        "r": retain,
                        "q": qos
                    }) + "\n")

            self.queue = []
            if self._debug: print("Queue saved to flash")

        except Exception as e:
            if self._debug: print("Flash error:", e)

    async def _flash_flush_loop(self):
        if not self.queue_file:
            return

        while True:
            await asyncio.sleep(5)

            if not self._file_exists():
                continue

            try:
                new_lines = []

                with open(self.queue_file, "r") as f:
                    for line in f:
                        msg = ujson.loads(line)

                        try:
                            await self.client.publish(
                                msg["t"].encode(),
                                msg["p"].encode(),
                                retain=msg["r"],
                                qos=msg["q"]
                            )
                        except:
                            new_lines.append(line)

                with open(self.queue_file, "w") as f:
                    for line in new_lines:
                        f.write(line)

            except Exception as e:
                if self._debug: print("Flash flush error:", e)

    def _file_exists(self):
        try:
            os.stat(self.queue_file)
            return True
        except:
            return False