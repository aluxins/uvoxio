from uvoxio.core.queues.messages.event import Event
from uvoxio.core.queues.fifo_queue import FIFOQueue


class EventQueue(FIFOQueue):
    """
    FIFO event queue.

    Used to transfer events between services
    and device drivers.

    Each queue item consists of two fields:

        (event_type, event_data)

    where

        event_id — event code;
        event_data — arbitrary event data.

    The queue is implemented as a ring buffer,
    so push() and pop() operations run in O(1)
    without memory reallocation.

    Examples:

        bus = EventQueue(
            events={
                "EVT_WIFI_CONNECT": 1,
                "EVT_MQTT_CONNECT": 2,
            }
        )

        bus.push(bus.EVT_WIFI_CONNECTED, True)

        event = Event()

        if bus.pop(event):

            id = event.id
            data = event.data

            if id == bus.EVT_WIFI_CONNECT:
                print(val)
    """

    def __init__(self, events=None, capacity=10):
        """
        Create an event queue.

        Args:
            events (dict):
                Dictionary of event names.
            capacity (int):
                Maximum number of events.
        """
        super().__init__(capacity)

        self._types = [0] * capacity
        self._data = [None] * capacity

        self._fill(events)

    def clear(self):
        """
        Clear the queue completely.
        """
        for i in range(self._capacity):
            self._types[i] = 0
            self._data[i] = None

        super().clear()

    def push(self, event_type, event_data):
        """
        Add an event.

        Args:
            event_type (int):
                Event code.

            event_data:
                Event data.

        Returns:
            bool

            True — the event was added successfully.
            False — the queue is full.
        """
        if self.is_full():
            return False

        self._types[self._tail] = event_type
        self._data[self._tail] = event_data

        self._tail = (self._tail + 1) % self._capacity
        self._size += 1

        return True

    def pop(self, event: Event):
        """
        Remove the first event.

        Args:
            event (Event):
                Event container.

        Returns:
            bool

            True — an event was retrieved.
            False — the queue is empty.
        """
        if self.is_empty():
            return False

        event.id = self._types[self._head]
        event.data = self._data[self._head]

        self._types[self._head] = 0
        self._data[self._head] = None

        self._head = (self._head + 1) % self._capacity
        self._size -= 1

        return True

    def _fill(self, events: dict = None):

        if not events:
            return

        used_ids = set()

        for event, event_id in events.items():

            if not isinstance(event_id, int) or event_id < 0:
                raise ValueError("Event ID must be a non-negative integer")

            if event_id in used_ids:
                raise ValueError("Duplicate event ID: %s" % event_id)

            if not event.startswith("EVT_"):
                raise ValueError("Invalid event name: %s" % event)

            setattr(self, event, event_id)
            used_ids.add(event_id)