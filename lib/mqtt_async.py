from lib.robust2 import robust2
import uasyncio as asyncio
import ujson
from urandom import getrandbits
from time import ticks_add, ticks_diff, ticks_ms
from core.queues.mqtt_queue import MQTTQueue
from core.queues.mqtt_message import MQTTMessage


class MQTTAsync:
    """
    Асинхронный сервис MQTT.

    Обеспечивает надежную доставку MQTT сообщений и полностью
    инкапсулирует работу с библиотекой robust2.

    Основные функции:

    - автоматическое подключение к MQTT брокеру;
    - переподключение с экспоненциальным backoff и jitter;
    - периодическое обслуживание соединения;
    - отправка сообщений из локальной очереди;
    - получение входящих сообщений;
    - контроль состояния соединения;
    - повторная подписка после восстановления соединения;
    - генерация событий подключения/отключения.

    Для накопления исходящих сообщений используется MQTTQueue,
    которая автоматически переносит сообщения между RAM и Flash
    памятью при необходимости.

    Приложение взаимодействует только с MQTTAsync и не зависит
    от особенностей реализации MQTT клиента robust2.

    Example:
        config = {
            "client_id": "device01",
            "host": "192.168.1.100",
            "user": "user",
            "password": "password",
        }

        def on_message(topic, payload, retained, qos):
            print(topic, payload)

        mqtt = MQTTAsync(config, on_message)

        await mqtt.start()
    """

    # Максимальное количество сообщений, передаваемых
    # клиенту mqtt из очереди за один проход.
    PUBLISH_PACKED = 5

    # Задержка (в ms) между отправками пакетов
    # сообщений клиенту mqtt.
    PUBLISH_DELAY = 2000

    # Максимальное количество сообщений, которые может
    # хранить клиент mqtt в своих внутренних очередях.
    MQTT_QUEUE_SIZE = 10

    # Пороги переподключения клиента mqtt (в ms).
    RETRY_MIN = 2_000
    RETRY_MAX = 70_000

    RE_CREATION = 10_000

    def __init__(self, config, queue: MQTTQueue, callback, callback_pid=None, callback_status=None, debug=False):
        """
        Args:
            config (dict):
                MQTT client configuration.

                Required keys:
                    client_id (str)
                    host (str)

                Optional keys:
                    port (int)
                    user (str)
                    password (str)
                    keepalive (int)
                    socket_timeout (int)
                    message_timeout (int)
                    queue_limit (int)
                    subs (list)
                    queue_normal_limit (int)
                    queue_priority_limit (int)
                    queue_normal_spill_batch (int)
                    queue_priority_spill_batch (int)

            callback (callable):
                Function called when an MQTT message is received.

            callback_pid (Callable):
                Function called the value of the send message PID.

            callback_status (Callable):
                Function called the status of a previously sent message.

            debug (bool):
                Enable debug logging.
        """

        # -----------------------------------------------------------------
        # Configuration
        # -----------------------------------------------------------------

        self._client_task = None
        self.config = config
        self._callback = callback
        self._callback_pid = callback_pid
        self._callback_status = callback_status
        self._debug = debug

        # -----------------------------------------------------------------
        # MQTT client
        # -----------------------------------------------------------------

        self.client = None
        self._connected = False
        self._last_exception = None
        self._client_re_creation = 0
        self.recreate_needed = False

        # -----------------------------------------------------------------
        # Service state
        # -----------------------------------------------------------------

        self._task = None
        self._running = False
        self._last_ping = 0

        # -----------------------------------------------------------------
        # Publish queue
        # -----------------------------------------------------------------

        self.queue = queue
        self._message_push = MQTTMessage()
        self._message_pop = MQTTMessage()
        self._message_return = MQTTMessage()

        # -----------------------------------------------------------------
        # Reconnection
        # -----------------------------------------------------------------

        self._retry_interval = self.RETRY_MIN
        self._next_retry = 0
        self._reconnecting = False

        self._next_ping = None
        self._next_flush_queue = None

        if self._debug: print("MQTTAsync init")


    # ------------------------
    # INIT
    # ------------------------

    def _create_client(self):

        if self._debug: print("MQTTAsync: create client")

        class MQTTClient(robust2.MQTTClient):
            DEBUG = self._debug

        self.client = MQTTClient(
            client_id=self.config["client_id"],
            server=self.config["host"],
            port=self.config.get("port", 1883),
            user=self.config.get("user"),
            password=self.config.get("password"),
            keepalive=self.config.get("keepalive", 30),
            socket_timeout=self.config.get("socket_timeout", 5),
            message_timeout=self.config.get("message_timeout", 10),
        )

        # подписка на callback
        self.client.set_callback(self._callback)

        # подписка на callback статуса сообщений
        if self._callback_status:
            self.client.set_callback_status(self._callback_status)

        # подключение (robust2 сам держит reconnect)
        self.client.connect()

        # подписки
        for topic, qos in self.config.get("subs", []):
            self.client.subscribe(topic, qos)

    # ------------------------
    # CONNECT
    # ------------------------

    async def start(self):
        if self._debug: print("MQTT started")

        self._running = True

        self._create_client()

        # запускаем фоновые задачи
        self._client_task = asyncio.create_task(
            self._client_loop()
        )

        if self._debug: print("MQTT run")

    async def stop(self):

        if self._debug: print("MQTT stopped")

        self._running = False

        if self.client:

            try:
                self.client.disconnect()
            except Exception as e:
                self._on_exception(e)

        self.client = None


    # ------------------------
    # PUBLISH
    # ------------------------

    """async def publish(self, topic, payload, retain=False, qos=0, priority=False):

        if topic is None or payload is None:
            return False

        topic, payload = self._prepare(topic, payload)

        self._message_push.set(topic, payload, retain, qos, priority)

        self.queue.push(self._message_push)

        return True"""

    async def publish(self, message: MQTTMessage):

        if message.topic is None or message.payload is None:
            return False

        message.topic, message.payload = self._prepare(message.topic, message.payload)

        self._message_push.copy_from(message)

        self.queue.push(self._message_push)

        return True

    async def _flush_publish_queue(self):

        sent = 0

        while self.queue and sent < self.PUBLISH_PACKED:

            if self.client.is_conn_issue():
                return

            if (len(self.client.msg_to_send) >= self.MQTT_QUEUE_SIZE
                    or len(self.client.msg_to_confirm) >= self.MQTT_QUEUE_SIZE):
                return

            if self.queue.pop(self._message_pop):

                try:
                    pid = self.client.publish(
                        self._message_pop.topic,
                        self._message_pop.payload,
                        retain=self._message_pop.retain,
                        qos=self._message_pop.qos
                    )

                    if self._callback_pid:
                        self._callback_pid(pid)

                    sent += 1

                except Exception as e:
                    if self._debug: print(f"Error publish in mqtt client: {e}")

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


    async def _client_loop(self):

        now = ticks_ms()

        # Интервалы запуска задач.
        delay_next_ping = self.client.keepalive * 500  # половина keepalive

        self._next_ping = ticks_add(
            now,
            delay_next_ping
        )

        self._next_flush_queue = ticks_add(
            now,
            self.PUBLISH_DELAY
        )

        self._client_re_creation = ticks_add(
            now,
            self.RE_CREATION
        )

        while self._running:

            now = ticks_ms()

            # Обслуживание клиента.
            self._service_connection()

            # Поддержка keepalive.
            if ticks_diff(now, self._next_ping) >= 0:

                self._ping()

                self._next_ping = ticks_add(
                    now,
                    delay_next_ping
                )

            # Если соединение есть — отправляем очередь.
            if self._connected and ticks_diff(now, self._next_flush_queue) >= 0:

                await self._flush_publish_queue()

                self._next_flush_queue = ticks_add(
                    now,
                    self.PUBLISH_DELAY
                )

            # Если соединения нет — забираем очередь из robust2.
            if not self._connected:

                await self._queue_return()


                """if ticks_diff(now, self._client_re_creation) >= 0:

                    # Пересоздание mqtt-клиента.
                    self.recreate_needed = True

                    await self.stop()

                    self._client_re_creation = ticks_add(
                        now,
                        self.RE_CREATION
                    )

                if self.recreate_needed:
                    break"""

            await asyncio.sleep_ms(20)

    async def _queue_return(self):

        if len(self.client.msg_to_send) > 0:

            for data in self.client.msg_to_send:
                if data is not None:
                    self._message_return.set(*data)
                    await self.publish(self._message_return)

            self.client.msg_to_send[:] = []

        if len(self.client.msg_to_confirm) > 0:

            for data in self.client.msg_to_confirm:
                if data is not None:
                    self._message_return.set(*data)
                    await self.publish(self._message_return)

            self.client.msg_to_confirm.clear()

    def _service_connection(self):

        try:
            self.client.check_msg()
            self.client.send_queue()

        except Exception as e:
            self._on_exception(e)

        if self.client.is_conn_issue():

            self._connected = False

            now = ticks_ms()

            if not self._reconnecting:

                self._reconnecting = True
                self._next_retry = now

            elif ticks_diff(now, self._next_retry) >= 0:

                self._reconnect()

                self._next_retry = ticks_add(
                    now,
                    self._retry_interval
                )

                self._retry_interval = min(self._retry_interval * 2, self.RETRY_MAX)
                self._retry_interval += self._jitter()

        else:

            self._connected = True
            self._reconnecting = False

    def _jitter(self):
        delta = self._next_retry // 10  # 10 %

        jitter = getrandbits(8) % (delta * 2 + 1)

        return jitter

    def _reconnect(self):

        try:

            if self._debug: print(f"MQTT reconnecting. Next in {self._retry_interval / 1000} seconds.")

            self.client.reconnect()

            if not self.client.is_conn_issue():
                self._connected = True
                self._retry_interval = self.RETRY_MIN

                self._on_connected()

        except Exception as e:

            self._on_exception(e)

    def _on_connected(self):

        for topic, qos in self.config.get("subs", []):
            self.client.subscribe(topic, qos)

    def _on_exception(self, e):
        self._last_exception = e

    def error(self):
        return self._last_exception

    def _ping(self):

        if not self._connected:
            return

        try:
            self.client.ping()

        except Exception as e:
            self._on_exception(e)

    def things_to_do(self):
        """
        Сумма всех действий в очереди.
        Когда значение равно 0 - означает, что mqtt-клиент
        отправил все сообщения и все подписки

        Returns:
             0 (nothing to do) or int (number of things to do)

        """

        return self.client.things_to_do()

    def stats(self):
        return {
            "robust2": {
                "is_conn_issue": self.client.is_conn_issue(),
                "queue": {
                    "msg_to_send": len(self.client.msg_to_send),
                    "sub_to_send": len(self.client.sub_to_send),
                    "msg_to_confirm": len(self.client.msg_to_confirm),
                    "sub_to_confirm": len(self.client.sub_to_confirm),
                }
            },
            "MQTT Async": {
                "queue stats": self.queue.stats(),
                "queue": self.queue,
            }

        }