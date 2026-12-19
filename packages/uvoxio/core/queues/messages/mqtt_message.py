from uvoxio.core.queues.messages.queue_item import QueueItem


class MQTTMessage(QueueItem):
    """
    MQTT message.

    Used by MQTT queues and the MQTTAsync transport.

    This object is designed to minimize memory allocations.
    A single instance can be reused by the queue without creating new
    tuple/list objects on each push/pop.
    """

    __slots__ = (
        "topic",
        "payload",
        "retain",
        "qos",
        "priority",
        "timestamp",
        "attempts",
    )

    def __init__(self):
        self.topic = None
        self.payload = None
        self.retain = False
        self.qos = 0
        self.priority = False
        self.timestamp = 0
        self.attempts = 0

        self.clear()

    def set(
            self,
            topic,
            payload,
            retain=False,
            qos=0,
            priority=False,
            timestamp=0,
            attempts=0,
    ):
        """
        Fill in the message.
        """
        self.topic = topic
        self.payload = payload
        self.retain = retain
        self.qos = qos
        self.priority = priority
        self.timestamp = timestamp
        self.attempts = attempts

    def copy_from(self, other):
        """
        Copy data from another MQTTMessage.
        """
        self.topic = other.topic
        self.payload = other.payload
        self.retain = other.retain
        self.qos = other.qos
        self.priority = other.priority
        self.timestamp = other.timestamp
        self.attempts = other.attempts

    def clear(self):
        """
        Clear the message.
        """
        self.topic = None
        self.payload = None
        self.retain = False
        self.qos = 0
        self.priority = False
        self.timestamp = 0
        self.attempts = 0

    def __repr__(self):
        return (
            "MQTTMessage("
            "topic=%r, "
            "qos=%d, "
            "retain=%r, "
            "priority=%r, "
            "timestamp=%r, "
            "attempts=%r)"
        ) % (
            self.topic,
            self.qos,
            self.retain,
            self.priority,
            self.timestamp,
            self.attempts,
        )

    def encode(self):
        """
        Serialize the message.
        """

        if isinstance(self.topic, bytes):
            topic = self.topic.decode("utf-8")
        else:
            topic = self.topic

        if isinstance(self.payload, bytes):
            payload = self.payload.decode("utf-8")
        else:
            payload = self.payload

        return "%s|%d|%d|%d|%d|%d|%s" % (
            topic,
            self.qos,
            self.retain,
            self.priority,
            self.attempts,
            self.timestamp,
            payload
        )

    def decode(self, line):
        """
        Restore the message.
        """

        parts = line.split("|", 6)

        if len(parts) != 7:
            raise ValueError("Invalid MQTT record")

        self.topic = parts[0].encode()

        self.qos = int(parts[1])
        self.retain = bool(int(parts[2]))
        self.priority = int(parts[3])
        self.attempts = int(parts[4])
        self.timestamp = int(parts[5])

        self.payload = parts[6].encode()

        return self
