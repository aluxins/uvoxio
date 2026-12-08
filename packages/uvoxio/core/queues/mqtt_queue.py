from uvoxio.core.queues.fifo_queue import FIFOQueue
from uvoxio.core.queues.queue_ram import QueueRAM
from uvoxio.core.queues.persistent_queue import PersistentQueue
from uvoxio.core.flash_journal.flash_journal import FlashJournal
from uvoxio.core.queues.messages.mqtt_message import MQTTMessage


class MQTTQueue(FIFOQueue):
    """
    Очередь MQTT сообщений.

    Содержит две FIFO очереди:

    - priority
    - normal

    При извлечении сообщения всегда сначала
    обрабатываются приоритетные сообщения.
    """

    def __init__(
            self,
            normal_capacity=50,
            priority_capacity=10,
            normal_spill_batch=10,
            priority_spill_batch=5,
    ):

        ram_normal_queue = QueueRAM(MQTTMessage, normal_capacity)
        ram_priority_queue = QueueRAM(MQTTMessage, priority_capacity)

        flash_normal_queue = self._init_flash_queue("/flash/mqtt_normal", 8, 1 * 1024, True)
        flash_normal_queue.open()

        flash_priority_queue = self._init_flash_queue("/flash/mqtt_priority", 8, 1 * 1024, True)
        flash_priority_queue.open()

        self._priority = PersistentQueue(
            MQTTMessage(),
            ram_priority_queue,
            flash_priority_queue,
            priority_spill_batch
        )

        self._normal = PersistentQueue(
            MQTTMessage(),
            ram_normal_queue,
            flash_normal_queue,
            normal_spill_batch
        )

    # ==========================================================

    def _init_flash_queue(
            self,
            path="/flash/mqtt",
            segment_count=8,
            segment_size=4 * 1024,
            circular=True
    ):

        queue = FlashJournal(path, segment_count, segment_size, circular)

        try:

            queue.open()

        except:

            queue.format()

            queue.open()

        return queue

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

    def peek(self, out):

        msg = self._priority.peek(out)

        if msg:
            return msg

        return self._normal.peek(out)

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