import os

from core.queues.fifo_queue import FIFOQueue
from core.queues.queue_item import QueueItem


class FlashJournal:
    """
    Журнал сообщений во Flash памяти.

    Особенности:

    - append-only журнал (существующие записи не изменяются);
    - данные переживают перезагрузку питания;
    - хранение осуществляется в нескольких кольцевых сегментах;
    - pop() не переписывает файлы;
    - предназначен для хранения MQTT сообщений, логов и других очередей.

    Структура каталога:

    data/
        meta.dat
        000.dat
        001.dat
        002.dat
        003.dat
    """

    META_FILE = "meta.dat"

    def __init__(
            self,
            directory="/flash/data",
            segments=4,
            segment_size=16 * 1024,
            circular=False
    ):

        self.directory = directory

        self.segment_count = segments
        self.segment_size = segment_size
        self.circular = circular

        self.last_error = None

        #
        # Положение записи
        #
        self.write_segment = 0
        self.write_offset = 0

        #
        # Положение чтения
        #
        self.read_segment = 0
        self.read_offset = 0

        #
        # Глобальные идентификаторы сообщений.
        #
        self.write_id = 0
        self.read_id = 0

        #
        # Создаем структуру файлов.
        #
        self._prepare()

        #
        # Загружаем состояние.
        #
        self._count_save_meta = 0
        self._load_meta()


    def _prepare(self):
        """
        Подготовка каталога.
        """

        self._makedirs(self.directory)

        #
        # Создаем сегменты.
        #
        for i in range(self.segment_count):

            filename = self._segment_name(i)

            try:
                open(filename, "ab").close()
            except OSError as e:
                self.last_error = e

        #
        # Создаем meta.dat
        #
        try:
            open(self._meta_name(), "ab").close()
        except OSError:
            pass

    def _segment_name(self, index):

        return "%s/%03d.dat" % (
            self.directory,
            index
        )


    def _meta_name(self):

        return "%s/%s" % (
            self.directory,
            self.META_FILE
        )

    def _load_meta(self):
        """
        Загрузка meta-файла.
        """

        try:

            with open(self._meta_name()) as f:

                line = f.readline()

            if not line:
                self._save_meta()
                return

            parts = line.strip().split("|")

            if len(parts) != 7:
                raise ValueError("parts")

            self.write_segment = int(parts[0])
            self.write_offset = int(parts[1])

            self.read_segment = int(parts[2])
            self.read_offset = int(parts[3])

            self.write_id = int(parts[4])
            self.read_id = int(parts[5])

            self._count_save_meta = int(parts[6])

            self._correct_meta()

        except Exception as e:

            self.last_error = e

            #
            # Если meta поврежден —
            # начинаем сначала.
            #

            self.write_segment = 0
            self.write_offset = 0

            self.read_segment = 0
            self.read_offset = 0

            self.write_id = 0
            self.read_id = 0

            self._count_save_meta = 0

            self._save_meta()

    def _save_meta(self):
        """
        Сохранение meta-файла.
        """
        self._count_save_meta += 1

        try:
            with open(self._meta_name(), "w") as f:
                f.write(
                    "%d|%d|%d|%d|%d|%d|%d" % (
                        self.write_segment,
                        self.write_offset,
                        self.read_segment,
                        self.read_offset,
                        self.write_id,
                        self.read_id,
                        self._count_save_meta
                    )
                )

        except OSError as e:
            self.last_error = e
            self._count_save_meta -= 1

    def _correct_meta(self):
        """
        Проверяем корректность значений.
        """

        if not (0 <= self.write_segment < self.segment_count):
            raise ValueError("write_segment")

        if not (0 <= self.read_segment < self.segment_count):
            raise ValueError("read_segment")

        if self.write_offset < 0:
            raise ValueError("write_offset")

        if self.read_offset < 0:
            raise ValueError("read_offset")

        if self.write_offset > self.segment_size:
            raise ValueError("write_offset")

        if self.read_offset > self.segment_size:
            raise ValueError("read_offset")

        if self.write_id < 0:
            raise ValueError("write_id")

        if self.read_id < 0:
            raise ValueError("read_id")

        if self._count_save_meta < 0:
            raise ValueError("count_save_meta")

    def _next_write_segment(self):
        """
        Переключение сегмента записи.
        """

        self.write_segment = (
            self.write_segment + 1
        ) % self.segment_count

        self.write_offset = 0

        #
        # Новый сегмент очищаем.
        #
        open(
            self._segment_name(
                self.write_segment
            ),
            "wb"
        ).close()

        self._save_meta()

    def _next_read_segment(self):
        """
        Переключение сегмента чтения.
        """

        self.read_segment = (
            self.read_segment + 1
        ) % self.segment_count

        self.read_offset = 0

        self._save_meta()

    def stats(self):

        return {

            "write_segment": self.write_segment,
            "write_offset": self.write_offset,

            "read_segment": self.read_segment,
            "read_offset": self.read_offset,

            "write_id": self.write_id,
            "read_id": self.read_id,

            "segments": self.segment_count,

            "count_save_meta": self._count_save_meta
        }

    def clear(self):

        for i in range(self.segment_count):

            open(
                self._segment_name(i),
                "wb"
            ).close()

        self.write_segment = 0
        self.write_offset = 0

        self.read_segment = 0
        self.read_offset = 0

        self._save_meta()

        self.last_error = None

    def _makedirs(self, path):
        """
        Создает каталог со всеми отсутствующими родительскими
        директориями.
        """

        parts = path.split("/")

        current = ""

        for part in parts:

            if not part:
                continue

            current += "/" + part

            try:
                os.mkdir(current)
            except OSError as e:
                self.last_error = e

    def append(self, line):
        """
        Добавить запись в журнал.

        Возвращает False если журнал заполнен.
        """

        filename = self._segment_name(self.write_segment)

        encoded = line + "\n"

        size = os.stat(filename)[6]

        #
        # Не помещается в текущий сегмент
        #
        if size + len(encoded) > self.segment_size:

            next_segment = (
                                   self.write_segment + 1
                           ) % self.segment_count

            #
            # Журнал полностью заполнен
            # Если журнал кольцевой, просто сдвигаем сегмент чтения и жертвуем самым старым сегментом целиком.
            #
            if next_segment == self.read_segment:
                if self.circular:
                    self._next_read_segment()
                else:
                    return False

            self._next_write_segment()

            filename = self._segment_name(
                self.write_segment
            )

        with open(filename, "a") as f:
            f.write(encoded)

        self.write_offset += len(encoded) # self.write_offset = os.stat(filename)[6]

        self.write_id += 1

        # self._save_meta()

        return True

    def append_fifo(self, queue: FIFOQueue, item: QueueItem, count: int | None = None):
        """
        Переместить содержимое FIFO очереди в журнал.

        Args:
            queue (FIFOQueue):
                Очередь, реализующая интерфейс FIFOQueue.

            item (QueueItem):
                Контейнер элемента очереди
                (MQTTMessage, Event, LogRecord и т.п.).
            count (None or int):
                Какое количество сообщений переносить.
                None - перенести все.

        Returns:
            int:
                Количество сохраненных сообщений.
        """

        saved = 0

        filename = self._segment_name(
            self.write_segment
        )

        f = open(filename, "a")

        try:

            while queue.pop(item):

                if count is not None and saved >= count:
                    break

                encoded = item.encode() + "\n"

                #
                # Проверяем, помещается ли запись
                # в текущий сегмент.
                #
                if self.write_offset + len(encoded) > self.segment_size:

                    f.close()

                    next_segment = (
                                           self.write_segment + 1
                                   ) % self.segment_count

                    #
                    # Журнал заполнен.
                    #
                    if next_segment == self.read_segment:

                        if self.circular:

                            #
                            # Жертвуем самым старым сегментом.
                            #
                            self._next_read_segment()

                        else:
                            break

                    self._next_write_segment()

                    filename = self._segment_name(
                        self.write_segment
                    )

                    f = open(filename, "a")

                f.write(encoded)

                self.write_offset += len(encoded)

                saved += 1

        finally:

            try:
                f.close()
            except Exception as e:
                self.last_error = e

        self.write_id += saved

        return saved

    def peek(self, item: QueueItem):
        """
        Возвращает первую запись без удаления.
        """

        if self.is_empty():
            return None

        filename = self._segment_name(
            self.read_segment
        )

        try:

            with open(filename, "r") as f:

                f.seek(self.read_offset)

                line = f.readline()

                if not line:
                    return None

                item.decode(line.rstrip("\n"))

                return item

        except OSError:

            return None

    def pop(self, item: QueueItem):
        """
        Извлечь первое сообщение.
        """

        if self.is_empty():
            return False

        filename = self._segment_name(
            self.read_segment
        )

        try:

            with open(filename, "r") as f:

                f.seek(self.read_offset)

                line = f.readline()

                if not line and len(line) == 0:
                    return False

                self.read_offset = f.tell()

                item.decode(line.rstrip("\n"))

        except OSError:

            return False

        #
        # Конец сегмента?
        #
        file_size = os.stat(filename)[6]

        if self.read_offset >= file_size:
            #
            # очищаем сегмент
            #
            open(filename, "wb").close()

            self._next_read_segment()

        self.read_id += 1

        # При кольцевой записи это не сработает. Счетчик записи
        # сообщений может превысить вместимость всех сегментов.
        if self.read_id == self.write_id:
            self._save_meta()

        return True

    def is_empty(self):
        """
        Возвращает True если журнал пуст.
        """

        if self.read_segment != self.write_segment:
            return False

        return self.read_offset == self.write_offset

    def __repr__(self):

        return (
            "FlashJournal("
            "segment=%d/%d, "
            "read=%d:%d, "
            "write=%d:%d, "
            "id=%d:%d)"
        ) % (
            self.segment_count,
            self.segment_size,

            self.read_segment,
            self.read_offset,

            self.write_segment,
            self.write_offset,

            self.write_id,
            self.read_id
        )

    def checkpoint(self):
        """
        Зафиксировать текущее состояние журнала.

        Используется перед отключением питания
        или после записи критически важных данных.
        """

        self._save_meta()

    def __len__(self):
        """
        Возвращает количество сообщений в журнале.
        """

        return self.write_id - self.read_id