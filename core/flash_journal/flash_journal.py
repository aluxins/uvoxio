import os

from core.flash_journal.segment import Segment
from core.flash_journal.segment_header import SegmentHeader


class FlashJournal:
    """
    Журнал сообщений, сохраняющий данные во флеш-памяти.

    Журнал состоит из нескольких сегментов фиксированного размера. В каждый
    момент времени только один сегмент находится в состоянии ACTIVE и
    используется для записи новых сообщений.

    После заполнения активного сегмента запись автоматически продолжается
    в следующем сегменте.

    Поддерживаются два режима работы:

    * Линейный (circular=False)
        После заполнения всех сегментов дальнейшая запись невозможна и
        генерируется исключение FlashJournalError.

    * Кольцевой (circular=True)
        После заполнения всех сегментов самые старые данные автоматически
        перезаписываются новыми сообщениями.

    Каждое сообщение получает монотонно возрастающий идентификатор записи,
    используемый для восстановления последовательности сегментов после
    перезапуска устройства.

    Класс обеспечивает:
        * автоматическое восстановление состояния журнала;
        * проверку целостности сегментов;
        * последовательную запись сообщений;
        * чтение сообщений в порядке их записи;
        * поддержку кольцевой перезаписи.
    """

    def __init__(
            self,
            path,
            segment_count=4,
            segment_size=4096,
            circular=False
    ):
        """
        Создать экземпляр журнала.

        Args:
            path (str):
                Каталог, в котором будут храниться файлы сегментов.

            segment_count (int):
                Количество сегментов журнала.
                Должно быть не менее двух.

            segment_size (int):
                Максимальный размер файла сегмента в байтах,
                включая заголовок и все сообщения.

            circular (bool):
                Режим работы журнала.

                False — линейный журнал. После заполнения всех сегментов
                запись прекращается и генерируется исключение.

                True — кольцевой журнал. После заполнения всех сегментов
                самые старые сегменты автоматически очищаются и используются
                повторно.

        Raises:
            ValueError:
                Переданы некорректные параметры конструктора.
        """

        if segment_count < 1:
            raise ValueError("segment_count must be >= 1")

        if segment_size < 256:
            raise ValueError("segment_size must be >= 256")

        self.path = path.rstrip("/")

        self.segment_count = segment_count
        self.segment_size = segment_size
        self.circular = circular

        # Все сегменты журнала
        self.segments = []

        # Сегмент для записи
        self.write_segment = None

        # Сегмент для чтения
        self.read_segment = None

        # Номер следующего сообщения
        self.next_record_id = 1

        # Счетчик сообщений
        self.record_count = 0


    #####################
    # Open              #
    #####################

    def open(self):

        # Создаем каталог журнала
        self._makedirs(self.path)

        self.segments.clear()

        for segment_id in range(self.segment_count):

            segment = Segment(self.path, segment_id)

            self.segments.append(segment)

            try:
                segment.open()
            except OSError:
                segment.create()
                segment.open()

            segment.load_header()

        self.recover()

    @staticmethod
    def _makedirs(path):
        """
        Создать каталог со всеми отсутствующими
        родительскими директориями.
        """

        parts = path.split("/")

        current = ""

        for part in parts:

            if not part:
                continue

            current += "/" + part

            try:
                os.listdir(current)

            except OSError:

                try:
                    os.mkdir(current)

                except OSError as e:
                    raise FlashJournalError(
                        f"Error creating the directory '{current}': {e}"
                    )

    def recover(self):
        """
        Восстановить состояние журнала после открытия сегментов.

        Raises:
            FlashJournalError: журнал поврежден и не может быть восстановлен.
        """

        self._validate_segments()

        empty, active, closed = self._classify_segments()

        self._validate_state_counts(
            empty,
            active,
            closed,
        )

        used = self._get_used_segments(
            active,
            closed,
        )

        self._validate_record_sequence(
            used,
        )

        self._restore_segments(
            used,
        )

        self._restore_next_record_id()

        self._restore_record_count()

    def _get_used_segments(
            self,
            active_segments,
            closed_segments,
    ):
        """
        Вернуть используемые сегменты в логическом порядке.

        Args:
            active_segments: список ACTIVE сегментов.
            closed_segments: список CLOSED сегментов.

        Returns:
            list: список используемых сегментов,
                отсортированных по first_id.
        """

        used_segments = closed_segments + active_segments

        used_segments.sort(
            key=lambda segment: segment.header.first_id
        )

        return used_segments

    def _restore_segments(self, used_segments):
        """
        Восстановить рабочие указатели журнала.

        Args:
            used_segments: используемые сегменты
                в логическом порядке.
        """

        if used_segments:
            self.read_segment = used_segments[0]
            self.write_segment = used_segments[-1]
        else:
            self.read_segment = self.segments[0]
            self.write_segment = self.segments[0]

    def _restore_next_record_id(self):

        header = self.write_segment.header

        if header.is_empty():
            self.next_record_id = 1
        else:
            self.next_record_id = (
                header.first_id +
                header.record_count
            )

    def _restore_record_count(self):
        """
        Восстановить количество непрочитанных записей.
        """

        self.record_count = 0

        for segment in self.segments:
            self.record_count += (
                segment.header.unread_record_count
            )

    #####################
    # Validate          #
    #####################

    def _validate_segments(self):
        """
        Проверить корректность каждого сегмента.
        """

        for segment in self.segments:
            self._validate_segment(segment)

    def _validate_segment(self, segment):

        header = segment.header

        if header.state == header.STATE_EMPTY:
            self._validate_empty_invariants(segment)

        elif header.state == header.STATE_ACTIVE:
            self._validate_active_invariants(segment)

        elif header.state == header.STATE_CLOSED:
            self._validate_closed_invariants(segment)

        else:
            raise FlashJournalError(...)

    def _validate_empty_invariants(self, segment):
        """Проверка инвариантов пустого сегмента."""

        header = segment.header

        if header.record_count != 0:
            raise FlashJournalError(
                f"Segment {header.segment}: "
                f"STATE_EMPTY requires record_count == 0"
            )

        if header.first_id != 0:
            raise FlashJournalError(
                f"Segment {header.segment}: "
                f"STATE_EMPTY requires first_id == 0"
            )

        if header.read_offset != header.HEADER_SIZE:
            raise FlashJournalError(
                f"Segment {header.segment}: "
                f"STATE_EMPTY requires read_offset == HEADER_SIZE, not {header.read_offset}"
            )

        if segment.write_offset != header.HEADER_SIZE:
            raise FlashJournalError(
                f"Segment {header.segment}: "
                f"STATE_EMPTY requires write_offset == HEADER_SIZE, not {segment.write_offset}"
            )

    def _validate_active_invariants(self, segment):
        """Проверка инвариантов активного сегмента."""

        header = segment.header

        if header.read_offset < header.HEADER_SIZE:
            raise FlashJournalError(
                f"Segment {header.segment}: "
                f"read_offset before header"
            )

        if segment.write_offset > self.segment_size:
            raise FlashJournalError(
                f"Segment {header.segment}: "
                f"write_offset outside segment"
            )

        if header.read_offset > segment.write_offset:
            raise FlashJournalError(
                f"Segment {header.segment}: "
                f"read_offset exceeds write_offset"
            )

    def _validate_closed_invariants(self, segment):
        """Проверка инвариантов закрытого сегмента."""

        self._validate_active_invariants(segment)

    def _classify_segments(self):
        """
        Разделить сегменты по состояниям.

        Returns:
            tuple:
                (
                    empty_segments,
                    active_segments,
                    closed_segments
                )
        """

        empty_segments = []
        active_segments = []
        closed_segments = []

        for segment in self.segments:

            state = segment.header.state

            if state == SegmentHeader.STATE_EMPTY:
                empty_segments.append(segment)

            elif state == SegmentHeader.STATE_ACTIVE:
                active_segments.append(segment)

            elif state == SegmentHeader.STATE_CLOSED:
                closed_segments.append(segment)

            else:
                raise FlashJournalError(
                    "Unknown segment state: {}".format(state)
                )

        return (
            empty_segments,
            active_segments,
            closed_segments,
        )

    def _validate_state_counts(
            self,
            empty_segments,
            active_segments,
            closed_segments,
    ):
        """
        Проверить допустимое количество сегментов каждого состояния.
        """

        if len(active_segments) > 1:
            raise FlashJournalError(
                "Journal contains multiple ACTIVE segments."
            )

        if closed_segments and not active_segments:
            raise FlashJournalError(
                "Journal contains CLOSED segments without ACTIVE segment."
            )

        used = len(active_segments) + len(closed_segments)

        if used == 0:

            if len(empty_segments) != self.segment_count:
                raise FlashJournalError(
                    "Empty journal must contain only EMPTY segments."
                )

            return

        if len(active_segments) != 1:
            raise FlashJournalError(
                "Non-empty journal must contain exactly one ACTIVE segment."
            )

    def _validate_record_sequence(self, used_segments):
        """
        Проверить последовательность идентификаторов записей.
        """

        if not used_segments:
            return

        previous = used_segments[0]

        for current in used_segments[1:]:

            expected = (
                    previous.header.first_id +
                    previous.header.record_count
            )

            if current.header.first_id != expected:
                raise FlashJournalError(
                    "Broken record sequence."
                )

            previous = current

        if used_segments[-1].header.state != SegmentHeader.STATE_ACTIVE:
            raise FlashJournalError(
                "Last segment must be ACTIVE."
            )


    #####################
    # Append            #
    #####################

    def append(self, line):
        """
        Добавить запись в журнал.

        Args:
            line (str): Строка без символов перевода строки.

        Returns:
            bool: True - запись добавлена, False - не добавлена.

        Raises:
            FlashJournalError:
                Если журнал заполнен и circular=False.
        """

        written = self._append(line)

        self.write_segment.save_header()

        return written > 0

    def append_batch(self, lines):
        """
        Добавить несколько записей в журнал.

        Args:
            lines (list[str]): Пакет сообщений.

        Returns:
            int: Количество добавленных записей.

        Raises:
            FlashJournalError:
                Если журнал заполнен и circular=False.
        """

        if not lines:
            return 0

        written = 0

        for line in lines:
            if self._append(line):
                written += 1

        self.write_segment.save_header()

        return written

    def _append(self, line):

        self._ensure_write_segment(line)

        segment = self.write_segment

        if self.write_segment.header.is_empty():
            self.write_segment.header.activate(self.next_record_id)

        written = segment.append(line)

        self.write_segment.header.increment_record_count()

        self.next_record_id += 1

        self.record_count += 1

        return written

    def _next_segment(self, segment):
        """
        Вернуть следующий физический сегмент.
        """

        index = (segment.header.segment + 1) % self.segment_count
        return self.segments[index]

    def _prev_segment(self, segment):
        """
        Вернуть предыдущий физический сегмент.
        """

        index = (segment.header.segment - 1) % self.segment_count
        return self.segments[index]

    def _ensure_write_segment(self, line):
        """
        Переключение сегментов.
        """

        if self.write_segment.has_space(self.segment_size - len(line)):
            return

        self._close_write(self.write_segment)

        if self.write_segment != self.read_segment:
            self.write_segment.close()

        next_segment = self._next_segment(self.write_segment)

        if next_segment.header.is_empty():
            next_segment.activate(self.next_record_id)

        elif next_segment.header.is_closed():
            if not self.circular:
                raise FlashJournalError("Journal full error")

            next_segment.clear()
            next_segment.activate(self.next_record_id)

        else:
            raise FlashJournalError("ACTIVE segment found")

        if next_segment is self.read_segment:
            """self.read_segment = self._next_used_segment(
                self.read_segment
            )"""

            self.read_segment = self._next_segment(self.read_segment)

            if not self.read_segment.is_open():
                self.read_segment.open_only_read()

        self.write_segment = next_segment

    def _close_write(self, segment):
        segment.header.close()
        segment.save_header()


    #####################
    # Peek              #
    #####################

    def peek(self):
        """
        Прочитать первую непрочитанную запись, не удаляя её.

        Returns:
            tuple | None:
                (record, record_size), если запись существует.

                record (str) — содержимое записи без символов CR/LF.
                record_size (int) — размер записи в байтах вместе
                с символами окончания строки.

                None, если журнал пуст.
        """

        if self.is_empty():
            return None

        return self.read_segment.peek()

    #####################
    # Pop              #
    #####################

    def pop(self):
        """
        Получить и удалить следующую запись.

        Returns:
            str | None:
                Следующая запись или None, если журнал пуст.
        """

        if self.is_empty():
            return None

        record = self.read_segment.pop()

        self.read_segment.save_header()

        self.record_count -= 1

        if self.record_count == 0:
            return record

        if self.read_segment.header.is_exhausted():
            """self.read_segment = self._next_used_segment(
                self.read_segment
            )"""
            self.read_segment = self._next_segment(self.read_segment)

            if not self.read_segment.is_open():
                self.read_segment.open_only_read()

        return record

    def _next_used_segment(self, current_segment):
        """
        Вернуть следующий используемый сегмент.

        Args:
            current_segment (Segment): Текущий сегмент.

        Returns:
            Segment: Следующий используемый сегмент.

        Raises:
            FlashJournalError:
                Если текущий сегмент отсутствует среди используемых.
                Если следующего используемого сегмента не существует.
        """

        empty, active, closed = self._classify_segments()

        used_segments = self._get_used_segments(
            active,
            closed,
        )

        try:
            index = used_segments.index(current_segment)

        except ValueError:
            raise FlashJournalError(
                "Current segment is not a used segment."
            )

        if index + 1 >= len(used_segments):
            raise FlashJournalError(
                "Next used segment does not exist."
            )

        return used_segments[index + 1]

    def is_empty(self):
        """
        Проверить, пуст ли журнал.

        Returns:
            bool: True, если журнал не содержит непрочитанных записей.
        """

        return self.record_count == 0


    #####################
    # Format and repair #
    #####################

    def format(self):
        """
        Полностью удаляет содержимое всех сегментов
        и создаёт новый пустой журнал.
        """

        for segment in self.segments:
            segment.clear()


    def __len__(self):
        """
        Возвращает количество сообщений в журнале.
        """

        return self.record_count

    def __repr__(self):
        return (
            "FlashJournal("
            "path={!r}, "
            "segment_count={}, "
            "segment_size={}, "
            "circular={}, "
            "next_record_id={}, "
            "read_segment={}, "
            "write_segment={})"
        ).format(
            self.path,
            self.segment_count,
            self.segment_size,
            self.circular,
            self.next_record_id,
            self.read_segment.header.segment if self.read_segment else None,
            self.write_segment.header.segment if self.write_segment else None,
        )

    def stats(self):
        return self


class FlashJournalError(Exception):
    pass