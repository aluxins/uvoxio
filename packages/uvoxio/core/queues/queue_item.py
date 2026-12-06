class QueueItem:
    """
    Базовый класс для всех контейнеров
    """

    __slots__ = ()

    def clear(self):
        raise NotImplementedError

    def encode(self):
        raise NotImplementedError

    def decode(self, data):
        raise NotImplementedError

    def copy_from(self, other):
        pass