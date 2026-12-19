class FIFOQueue:
    """
    Base FIFO queue interface.

    FIFOQueue does not store data and does not know
    which objects are placed in the queue.

    The class contains shared queue state logic:

        - size;
        - capacity;
        - overflow check;
        - empty-state check;
        - state reset.

    Concrete implementations (EventQueue, MQTTQueue, etc.)
    inherit FIFOQueue and implement their own
    data storage and push()/pop() methods.
    They then automatically inherit a consistent API.
    """

    def __init__(self, capacity):
        """
        Create a queue.

        Args:
            capacity (int):
                Maximum number of elements.
        """
        self._capacity = capacity

        self._head = 0
        self._tail = 0
        self._size = 0

    def __len__(self):
        """
        Current number of elements.

        Returns:
            int
        """
        return self._size

    @property
    def capacity(self):
        """
        Maximum queue capacity.

        Returns:
            int
        """
        return self._capacity

    def is_empty(self):
        """
        Check whether the queue is empty.

        Returns:
            bool
        """
        return self._size == 0

    def is_full(self):
        """
        Check whether the queue is full.

        Returns:
            bool
        """
        return self._size == self._capacity

    def clear(self):
        """
        Clear the queue.

        Subclasses must clear their own data structures first,
        then call super().clear().
        """
        self._head = 0
        self._tail = 0
        self._size = 0

    def push(self, *args):
        """
        Add an item.

        Must be implemented by a subclass.
        """
        raise NotImplementedError()

    def pop(self, out):
        """
        Remove an item.

        Must be implemented by a subclass.
        """
        raise NotImplementedError()

    def __repr__(self):
        """
        String representation of the queue.

        For example:

            MQTTQueue size=12/50
        """
        return "%s size=%d/%d" % (
            self.__class__.__name__,
            self._size,
            self._capacity
        )