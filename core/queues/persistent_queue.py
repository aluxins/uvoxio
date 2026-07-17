class PersistentQueue:
    """
    Двухуровневая FIFO очередь.

    Первый уровень хранения:
        RAM очередь (быстрая).

    Второй уровень хранения:
        FlashJournal (медленная).

    Flash используется только при переполнении RAM.

    Оба хранилища реализуют единый интерфейс FIFOQueue.
    """

    def __init__(
            self,
            ram_queue,
            flash_queue,
            item,
            spill_batch=0
    ):
        """
        Args:
            ram_queue: FIFOQueue
            flash_queue: FIFOQueue
            item: QueueItem
            spill_batch: int:
                0 = перенести всю RAM очередь.
                >0 = перенести указанное количество сообщений.
        """

        self._ram = ram_queue
        self._flash = flash_queue

        #
        # Переиспользуемый контейнер.
        #
        self._item = item

        #
        # 0 = перенести всю RAM очередь.
        # >0 = перенести указанное количество сообщений.
        #
        self._spill_batch = spill_batch

    @property
    def capacity(self):

        return self._ram.capacity

    def push(self, *args):
        """
        Добавить сообщение.

        При переполнении RAM часть сообщений
        переносится во Flash.
        """

        if self._ram.push(*args):
            return True

        #
        # Освобождаем место.
        #
        self.spill()

        return self._ram.push(*args)

    def spill(self):
        """
        Перенести сообщения из RAM во Flash.
        """

        if self._spill_batch == 0:

            count = len(self._ram)

        else:

            count = min(
                self._spill_batch,
                len(self._ram)
            )

        return self._flash.append_fifo(
            self._ram,
            self._item,
            count
        )

    def peek(self):
        """
        Получить первое сообщение.
        """

        if not self._ram.is_empty():

            return self._ram.peek()

        line = self._flash.peek()

        if line is None:
            return None

        self._item.decode(line)

        return self._item

    def pop(self, item):
        """
        Удалить первое сообщение.
        """

        if not self._ram.is_empty():
            return self._ram.pop(item)

        return self._flash.pop(item)

    def clear(self):

        self._ram.clear()
        self._flash.clear()

    def is_empty(self):

        return (
            self._ram.is_empty() and
            self._flash.is_empty()
        )

    def __len__(self):

        return (
            len(self._ram) +
            len(self._flash)
        )

    def stats(self):

        return {

            "messages": len(self),

            "ram": repr(self._ram),

            "flash": self._flash.stats(),

            "spill_batch": self._spill_batch
        }

    def __repr__(self):

        return (
            "PersistentQueue "
            "(ram=%d flash=%d)"
        ) % (
            len(self._ram),
            len(self._flash)
        )