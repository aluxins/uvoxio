from uvoxio.core.queues.messages.queue_item import QueueItem


class Event(QueueItem):
    """
    Event container.

    Used to retrieve events from EventQueue
    without memory allocation.

    A single Event instance can be reused
    throughout the lifetime of a task.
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
        Reset the event contents.
        """
        self.id = 0
        self.data = None

    def __repr__(self):
        return "Event(type=%s, data=%r)" % (
            self.id,
            self.data
        )