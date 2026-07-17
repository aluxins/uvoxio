"""
Базовый интерфейс FIFO-очереди.

FIFOQueue не хранит никаких данных и не знает,
какие именно объекты помещаются в очередь.

Класс содержит общую логику состояния очереди:

    - размер;
    - емкость;
    - проверку переполнения;
    - проверку пустоты;
    - очистку состояния.

Конкретные реализации (EventQueue, MQTTQueue и др.)
наследуют FIFOQueue и самостоятельно реализуют
хранение данных и методы push()/pop().
"""


class FIFOQueue:
    """
    Базовый класс FIFO-очереди.

    Реализует общую механику очереди и предоставляет
    единый интерфейс для всех специализированных очередей.

    Наследники должны реализовать:

        push(...)
        pop(...)

    После этого они автоматически получают единый API.
    """

    def __init__(self, capacity):
        """
        Создать очередь.

        Args:
            capacity (int):
                Максимальное количество элементов.
        """
        self._capacity = capacity

        self._head = 0
        self._tail = 0
        self._size = 0

    def __len__(self):
        """
        Текущее количество элементов.

        Returns:
            int
        """
        return self._size

    @property
    def capacity(self):
        """
        Максимальная вместимость очереди.

        Returns:
            int
        """
        return self._capacity

    def is_empty(self):
        """
        Проверить, пуста ли очередь.

        Returns:
            bool
        """
        return self._size == 0

    def is_full(self):
        """
        Проверить, заполнена ли очередь.

        Returns:
            bool
        """
        return self._size == self._capacity

    def clear(self):
        """
        Очистить очередь.

        Наследники должны сначала очистить свои структуры
        данных, затем вызвать super().clear().
        """
        self._head = 0
        self._tail = 0
        self._size = 0

    def push(self, *args):
        """
        Добавить элемент.

        Должен быть реализован наследником.
        """
        raise NotImplementedError()

    def pop(self, out):
        """
        Извлечь элемент.

        Должен быть реализован наследником.
        """
        raise NotImplementedError()

    def __repr__(self):
        """
        Строковое представление очереди.

        Например:

            MQTTQueue size=12/50
        """
        return "%s size=%d/%d" % (
            self.__class__.__name__,
            self._size,
            self._capacity
        )