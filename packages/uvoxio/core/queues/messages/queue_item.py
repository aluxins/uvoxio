class QueueItem:
    """
    Base class for all containers.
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