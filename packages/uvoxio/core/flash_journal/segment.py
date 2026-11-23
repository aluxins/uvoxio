import os

from uvoxio.core.flash_journal.segment_header import SegmentHeader

# Поддержка sync для файловых систем.
_HAS_OS_SYNC = hasattr(os, "sync")


class Segment:
    """
    Работа с одним сегментом журнала.
    """

    __slots__ = (
        "filename",
        "header",
        "file",
        "write_offset",
    )

    def __init__(self, path, segment_id):
        """
        Args:
            path: каталог сегмента.
            segment_id: Id сегмента.
        """

        self.filename = "{}/{:03d}.dat".format(
            path,
            segment_id
        )
        self.header = SegmentHeader(segment_id)
        self.file = None

        self.write_offset = None

    def is_open(self):
        """
        Проверить, открыт ли файл сегмента.
        """

        return self.file is not None

    def open(self):
        """
        Открыть существующий сегмент.

        Raises:
            OSError: ошибка файловой системы.
            RuntimeError: сегмент уже открыт.
        """

        if self.file is not None:
            raise RuntimeError("Segment already open")

        self.file = open(self.filename, "r+b")

        self.write_offset = self.size()

    def open_only_read(self):

        if self.file is not None:
            raise RuntimeError("Segment already open")

        self.file = open(self.filename, "r+b")

    def close(self):
        """
        Закрыть файл сегмента.

        Повторный вызов допускается.
        """

        if self.file is not None:
            self.file.close()
            self.file = None

    def create(self):

        if self.file is not None:
            raise RuntimeError("Segment already open")

        self.header.create()

        self.file = open(self.filename, "w+b")

        try:
            self.save_header()

        finally:
            self.close()

    def activate(self, first_id):

        self.header.activate(first_id)
        self.save_header()

    def save_header(self):
        """
        Записать заголовок сегмента.
        """

        if self.file is None:
            raise RuntimeError("Segment is not open")

        self.file.seek(0)
        self.file.write(self.header.to_line().encode())
        self._sync(self.file)

    def load_header(self):
        """
        Считать заголовок сегмента.
        """

        self.file.seek(0)

        line = self.file.readline()

        self.header.from_line(line.decode())

    @staticmethod
    def _sync(file):
        file.flush()

        if _HAS_OS_SYNC:
            os.sync()

    def size(self):
        """
        Вернуть текущий размер файла сегмента в байтах.
        """

        pos = self.file.tell()
        self.file.seek(0, 2)
        size = self.file.tell()
        self.file.seek(pos)
        return size

    def has_space(self, record_size):
        """
        Проверить наличие свободного места для следующей записи.

        Args:
            record_size: Размер сегмента в байтах.

        Returns:

        """
        if record_size - self.size() <= 0:
            return False

        return True

    def seek_end(self):
        """
        Переместить указатель в конец файла.
        """

        self.file.seek(0, 2)

    def append(self, line):
        """
        Добавить запись в конец сегмента.

        Args:
            line (str): Строка без символов перевода строки.

        Returns:
            int: Количество записанных байт.

        Raises:
            RuntimeError: Если сегмент не открыт.
            TypeError: Если line не является строкой.
            ValueError: Если строка пустая или содержит символы перевода строки.
        """

        if self.file is None:
            raise RuntimeError("Segment is not open")

        if not isinstance(line, str):
            raise TypeError("line must be str")

        if not line:
            raise ValueError("line is empty")

        if "\n" in line or "\r" in line:
            raise ValueError("line must not contain CR/LF")

        self.seek_end()

        written = self.file.write(line)
        written += self.file.write("\n")

        self._sync(self.file)

        self.write_offset += written

        return written

    def peek(self):
        """
        Возвращает следующую запись без изменения состояния сегмента.

        Returns:
            str | None

        Raises:
            RuntimeError:
                Если сегмент не открыт.
                Если обнаружено повреждение структуры файла.
        """

        if self.file is None:
            raise RuntimeError(f"Segment {self.filename} is not open")

        if self.header.unread_record_count == 0:
            return None

        self._seek_read_position()

        line = self.file.readline().decode()
        record_size = len(line)

        if line == "":
            return None

        if line in ("\n", "\r\n"):
            raise RuntimeError("Empty record found")

        return line.rstrip("\r\n"), record_size

    def pop(self):

        result = self.peek()

        if result is None:
            return None

        line, record_size = result

        self.header.read_offset += record_size
        self.header.increment_read_record_count()

        self.save_header()

        return line

    def _seek_read_position(self):
        """
        Устанавливает файловый указатель на следующую запись.
        """

        if self.header.read_offset == 0:
            self.file.seek(0)
            self.file.readline()  # пропустить заголовок
        else:
            self.file.seek(self.header.read_offset)

    def clear(self):
        """
        Очистка файла сегмента.
        """

        self.close()

        os.remove(self.filename)

        self.create()

        self.open()

    def __repr__(self):
        return (
            "Segment(filename={!r}, open={}, header={!r})".format(
                self.filename,
                self.is_open(),
                self.header,
            )
        )
