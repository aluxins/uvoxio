from uvoxio.core.queues.messages.queue_item import QueueItem


class Event(QueueItem):
    """
    Контейнер события.

    Используется для получения событий из EventQueue
    без выделения памяти.

    Один экземпляр Event можно использовать
    повторно на протяжении всей работы задачи.
    """

    __slots__ = (
        "id",
        "data"
    )

    def __init__(self):
        self.id = 0
        self.data = None

        self.clear()

    def clear(self):
        """
        Сбросить содержимое события.
        """
        self.id = 0
        self.data = None

    def __repr__(self):
        return "Event(type=%s, data=%r)" % (
            self.id,
            self.data
        )