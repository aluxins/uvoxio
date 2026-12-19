from uvoxio.core.queues.messages.queue_item import QueueItem


class ZigbeeAttributes(QueueItem):
    """
    Message.

    Used by queues.

    This object is designed to minimize memory allocations.
    A single instance can be reused by the queue without creating new
    tuple/list objects on each push/pop.
    """

    __slots__ = (
        'ep',
        'attr',
        'cluster',
        'src',
        'value'
    )

    def __init__(self):
        self.ep = None
        self.attr = None
        self.cluster = None
        self.src = None
        self.value = None

        self.clear()

    def set(
            self,
            ep,
            attr,
            cluster,
            src,
            value
    ):
        """
        Fill in the message.
        """
        self.ep = ep
        self.attr = attr
        self.cluster = cluster
        self.src = src
        self.value = value

    def copy_from(self, other):
        """
        Copy data from another Message.
        """
        self.ep = other.ep
        self.attr = other.attr
        self.cluster = other.cluster
        self.src = other.src
        self.value = other.value

    def clear(self):
        """
        Clear the message.
        """
        self.ep = None
        self.attr = None
        self.cluster = None
        self.src = None
        self.value = None

    def __repr__(self):

        return (
            "ZigbeeAttributes("
            "ep=%r, "
            "attr=%r, "
            "cluster=%r, "
            "src=%r, "
            "value=%r"
        ) % (
            self.ep,
            self.attr,
            self.cluster,
            self.src,
            self.value,
        )

    def encode(self):
        """
        Serialize the message.
        """

        return "%d|%d|%d|%d|%d" % (
            self.ep,
            self.attr,
            self.cluster,
            self.src,
            self.value,
        )

    def decode(self, line):
        """
        Restore the message.
        """

        parts = line.split("|", 4)

        if len(parts) != 5:
            raise ValueError("Invalid ZigbeeAttributes record")

        self.ep = int(parts[0])
        self.attr = int(parts[1])
        self.cluster = int(parts[2])
        self.src = parts[3]
        self.value = parts[4]

        return self
