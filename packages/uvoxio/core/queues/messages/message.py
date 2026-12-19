from uvoxio.core.queues.messages.queue_item import QueueItem


class Message(QueueItem):
    """
    Message.

    Used by queues.

    This object is designed to minimize memory allocations.
    A single instance can be reused by the queue without creating new
    tuple/list objects on each push/pop.
    """

    __slots__ = (
        "data",
    )

    def __init__(self):
        self.data = None

        self.clear()

    def set(self, data):
        """
        Fill in the message.
        """
        self.data = data

    def copy_from(self, other):
        """
        Copy data from another Message.
        """
        self.data = other.data

    def clear(self):
        """
        Clear the message.
        """
        self.data = None

    def __repr__(self):
        return "Message(data=%r)" % self.data

    def encode(self):
        """
        Serialize the message.
        """

        if isinstance(self.data, bytes):
            data = self.data.decode("utf-8")
        else:
            data = self.data

        return "%s" % data

    def decode(self, line):
        """
        Restore the message.
        """

        self.data = line.encode()

        return self
