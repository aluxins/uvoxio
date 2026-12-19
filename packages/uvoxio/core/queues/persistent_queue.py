class PersistentQueue:
    """
    Two-level FIFO queue.

    First storage level:
        RAM queue (fast).

    Second storage level:
        FlashJournal (slower).

    Flash is used only when the RAM queue overflows.

    Both storage layers implement the same FIFOQueue interface.
    """

    def __init__(
            self,
            item,
            ram_queue,
            flash_queue=None,
            spill_batch=0
    ):
        """
        Args:
            ram_queue: FIFOQueue
            flash_queue: FIFOQueue
            item: QueueItem
            spill_batch: int:
                0 = move the entire RAM queue.
                >0 = move the specified number of messages.
        """

        self._ram = ram_queue
        self._flash = flash_queue

        #
        # Reusable container.
        #
        self._item = item

        #
        # spill_batch = 0 — move the entire RAM queue.
        # spill_batch > 0 — move the specified number of messages,
        # but no more than the current RAM queue size.
        #
        self._spill_batch = self._calc_spill_batch(spill_batch)

        #
        # Reusable buffer.
        #
        self._batch_buffer = [None] * self._spill_batch

    @property
    def capacity(self):

        return self._ram.capacity

    def push(self, *args):
        """
        Add a message.

        When RAM overflows, some messages are
        moved to Flash.
        """

        if self._ram.push(*args):
            return True

        #
        # Make room.
        #
        if self._flash is not None:
            self.spill()

        return self._ram.push(*args)

    def spill(self):
        """
        Move messages from RAM to Flash.
        """

        i = 0

        while self._ram.pop(self._item):

            if self._spill_batch is not None and i >= self._spill_batch:
                break

            self._batch_buffer[i] = self._item.encode()

            i += 1

        return self._flash.append_batch(self._batch_buffer)

    def _calc_spill_batch(self, spill_batch):

        if spill_batch == 0:
            return len(self._ram)

        else:
            return min(spill_batch, self.capacity)

    def peek(self, item):
        """
        Get the first message.
        """

        if not self._ram.is_empty():

            return self._ram.peek()

        if self._flash is not None:

            line = self._flash.peek()

            if line:
                return item.decode(line)

        return False

    def pop(self, item):
        """
        Remove the first message.
        """

        if not self._ram.is_empty():
            return self._ram.pop(item)

        if self._flash is not None:

            line = self._flash.pop()

            if line:
                return item.decode(line)

        return False

    def clear(self):

        self._ram.clear()

        if self._flash is not None:
            self._flash.clear()

    def is_empty(self):

        return (
            self._ram.is_empty() and
            (self._flash.is_empty() if self._flash is not None else True)
        )

    def __len__(self):

        return (
            len(self._ram) +
            (len(self._flash) if self._flash is not None else 0)
        )

    def stats(self):

        return {

            "messages": len(self),

            "ram": repr(self._ram),

            "flash": self._flash.stats() if self._flash is not None else None,

            "spill_batch": self._spill_batch
        }

    def __repr__(self):

        return (
            "PersistentQueue "
            "(ram=%d flash=%d)"
        ) % (
            len(self._ram),
            len(self._flash) if self._flash is not None else None
        )

    def is_full(self):
        pass