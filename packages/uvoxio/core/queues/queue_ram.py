from uvoxio.core.queues.fifo_queue import FIFOQueue


class QueueRAM(FIFOQueue):
    """
    Message queue (RAM).

    Fixed-size FIFO queue implemented as a ring buffer.

    Features:
    - performs no memory allocations at runtime;
    - stores pre‑created QueueItem objects;
    - supports O(1) push/pop operations;
    - compatible with FIFOQueue;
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
        # Pre-create all message objects.
        # No new objects are created at runtime.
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
        Add a QueueItem to the queue.

        Args:
            message : QueueItem

        Returns:
            Bool

            True — the message was enqueued.
            False — the queue is full.
        """

        # Queue overflow in non-circular mode.
        if not self.circular and self.is_full():
            return False

        # In circular mode, when a new message is about to overwrite
        # the oldest message, the head pointer advances to the next
        # unread message.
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
        Remove the first message.

        Args:
            out : QueueItem

        Returns:
            bool

            True — a message was retrieved.
            False — the queue is empty.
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
        Return the first message without removing it.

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
        Return queue statistics.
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

        return "QueueRAM size=%d/%d, head/tail=%d/%d" % (
            self._size,
            self._capacity,
            self._head,
            self._tail,
        )