class EventRingBuffer:
    """
    Circular event buffer.

    Usage:
    EVT_WIFI_CONNECT = 1
    ...

    bus = EventRingBuffer()

    # PRODUCER:
    bus.push(EVT_WIFI_CONNECT, True)

    # CONSUMER
    event = [0, None]
    while True:
        if bus.pop(event):

        evt = event[0]
        val = event[1]

            if evt == EVT_WIFI_CONNECT:
                print('Connect', val)

    """

    def __init__(self, size=10):

        self.size = size

        self.types = [0] * size
        self.data = [None] * size

        self.head = 0
        self.tail = 0
        self.count = 0

    # ===== PRODUCER =====

    def push(self, evt_type, evt_data):

        if self.count == self.size:
            return False  # overflow

        self.types[self.head] = evt_type
        self.data[self.head] = evt_data

        self.head = (self.head + 1) % self.size
        self.count += 1

        return True

    # ===== CONSUMER =====

    def pop(self, out):

        if self.count == 0:
            return False

        out[0] = self.types[self.tail]
        out[1] = self.data[self.tail]

        self.tail = (self.tail + 1) % self.size
        self.count -= 1

        return True
