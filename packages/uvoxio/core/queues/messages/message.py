from uvoxio.core.queues.messages.queue_item import QueueItem


class Message(QueueItem):
    """
    Сообщение.

    Используется очередями.

    Объект создан специально для минимизации выделений памяти.
    Один экземпляр может многократно использоваться очередью без создания
    новых tuple/list при каждом push/pop.
    """

    __slots__ = (
        "data",
    )

    def __init__(self):
        self.data = None

        self.clear()

    def set(self, data):
        """
        Заполнить сообщение.
        """
        self.data = data

    def copy_from(self, other):
        """
        Копировать данные из другого Message.
        """
        self.data = other.data

    def clear(self):
        """
        Очистить сообщение.
        """
        self.data = None

    def __repr__(self):
        return "Message(data=%r)" % self.data

    def encode(self):
        """
        Сериализовать сообщение.
        """

        if isinstance(self.data, bytes):
            data = self.data.decode("utf-8")
        else:
            data = self.data

        return "%s" % data

    def decode(self, line):
        """
        Восстановить сообщение.
        """

        self.data = line.encode()

        return self
