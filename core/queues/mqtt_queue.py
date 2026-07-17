"""
Очередь MQTT сообщений.

Содержит две FIFO очереди:

- priority
- normal

При извлечении сообщения всегда сначала
обрабатываются приоритетные сообщения.
"""

from core.queues.fifo_queue import FIFOQueue
from core.queues.mqtt_queue_ram import MQTTQueueRAM
from core.queues.persistent_queue import PersistentQueue
from core.flash_journal import FlashJournal
from core.queues.mqtt_message import MQTTMessage


class MQTTQueue(FIFOQueue):

    def __init__(
        self,
        capacity=50,
        priority_capacity=10
    ):

        priority_capacity = min(priority_capacity, capacity)

        self._priority = PersistentQueue(
            MQTTQueueRAM(priority_capacity),
            FlashJournal(
                directory="/flash/mqtt_priority",
                segments=8,
                segment_size=4 * 1024,
                circular=True
            ),
            MQTTMessage(),
            2
        )

        self._normal = PersistentQueue(
            MQTTQueueRAM(capacity - priority_capacity),
            FlashJournal(
                directory="/flash/mqtt_normal",
                segments=8,
                segment_size=4 * 1024,
                circular=True
            ),
            MQTTMessage(),
            10
        )

    # ==========================================================

    def __len__(self):

        return (
            len(self._priority) +
            len(self._normal)
        )

    @property
    def capacity(self):

        return (
            self._priority.capacity +
            self._normal.capacity
        )

    def is_empty(self):

        return (
            self._priority.is_empty() and
            self._normal.is_empty()
        )

    def is_full(self):

        return (
            self._priority.is_full() and
            self._normal.is_full()
        )

    def clear(self):

        self._priority.clear()
        self._normal.clear()

    # ==========================================================
    # Producer
    # ==========================================================

    def push(self, message):

        if message.priority:
            return self._priority.push(message)

        return self._normal.push(message)

    # ==========================================================
    # Consumer
    # ==========================================================

    def pop(self, out):

        if self._priority.pop(out):
            return True

        return self._normal.pop(out)

    def peek(self):

        msg = self._priority.peek()

        if msg:
            return msg

        return self._normal.peek()

    # ==========================================================

    def stats(self):

        return {

            "priority": self._priority.stats(),

            "normal": self._normal.stats(),

            "size": len(self),

            "capacity": self.capacity
        }

    def __repr__(self):

        return (
            "MQTTQueue("
            "priority=%d/%d, "
            "normal=%d/%d)"
        ) % (

            len(self._priority),
            self._priority.capacity,

            len(self._normal),
            self._normal.capacity
        )