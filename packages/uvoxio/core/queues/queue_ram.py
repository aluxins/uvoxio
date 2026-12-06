from uvoxio.core.queues.fifo_queue import FIFOQueue


class QueueRAM(FIFOQueue):
    """
    Очередь сообщений (RAM).

    FIFO очередь фиксированного размера на основе кольцевого буфера.

    Особенности:
    - не выделяет память во время работы;
    - хранит заранее созданные QueueItem;
    - поддерживает O(1) push/pop;
    - совместима с FIFOQueue;
    """

    def __init__(self, message, capacity=50, circular=False):
        """

        Args:
            message: QueueItem
            capacity: int
            circular: bool
        """

        super().__init__(capacity)

        self.circular = circular
        self._size = 0

        self._head = 0
        self._tail = 0

        #
        # Предварительно создаем все объекты сообщений.
        # Во время работы новые объекты не создаются.
        #
        self._messages = [
            message()
            for _ in range(capacity)
        ]

    # ==========================================================
    # FIFOQueue
    # ==========================================================

    def __len__(self):
        return self._size

    @property
    def capacity(self):
        return self._capacity

    def is_empty(self):
        return self._size == 0

    def is_full(self):
        return self._size == self._capacity

    def clear(self):

        for msg in self._messages:
            msg.clear()

        self._head = 0
        self._tail = 0
        self._size = 0

    # ==========================================================
    # Producer
    # ==========================================================

    def push(self, message):
        """
        Добавить QueueItem в очередь.

        Args:
            message : QueueItem

        Returns:
            Bool

            True  - сообщение помещено
            False - очередь заполнена
        """

        # Переполнение очереди в не кольцевом режиме.
        if not self.circular and self.is_full():
            return False

        # В кольцевом режиме когда новое сообщение стремится перезаписать
        # самое старое сообщение, сдвигается указатель head на следующее
        # непрочитанное сообщение.
        if self.circular and self._tail == self._head and self._size != 0:
            self._head = (self._head + 1) % self._capacity

        self._messages[self._tail].copy_from(message)

        self._tail = (self._tail + 1) % self._capacity
        self._size = min(self._size + 1, self._capacity)

        return True

    # ==========================================================
    # Consumer
    # ==========================================================

    def pop(self, out):
        """
        Извлечь первое сообщение.

        Args:
            out : QueueItem

        Returns:
            bool

            True  - сообщение получено
            False - очередь пуста
        """

        if self.is_empty():
            return False

        msg = self._messages[self._head]

        out.copy_from(msg)

        msg.clear()

        self._head = (self._head + 1) % self._capacity
        self._size -= 1

        return True

    def peek(self):
        """
        Возвращает первое сообщение без удаления.

        Returns:
            QueueItem | None
        """

        if self.is_empty():
            return None

        return self._messages[self._head]

    # ==========================================================
    # Iterator
    # ==========================================================

    def __iter__(self):

        idx = self._head

        for _ in range(self._size):

            yield self._messages[idx]

            idx = (idx + 1) % self._capacity

    # ==========================================================
    # Statistics
    # ==========================================================

    def stats(self):
        """
        Возвращает статистику очереди.
        """

        return {
            "size": self._size,
            "capacity": self._capacity,
            "free": self._capacity - self._size
        }

    # ==========================================================
    # Debug
    # ==========================================================

    def __repr__(self):

        return "MQTTQueueRAM size=%d/%d, head/tail=%d/%d" % (
            self._size,
            self._capacity,
            self._head,
            self._tail,
        )