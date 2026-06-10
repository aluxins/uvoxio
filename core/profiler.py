import gc
import time
import uasyncio as asyncio


class Profiler:
    """
    Профилировщик асинхронных задач и памяти.

    Внутренняя статистика задачи:

        - calls
            Количество выполненных вызовов.

        - total_us
            Суммарное время выполнения всех вызовов
            (wall-clock time, включая await).

        - max_runtime_us
            Максимальное время одного вызова.

        - mem_delta
            Накопленное изменение свободной памяти.

            dm > 0:
                свободной памяти стало меньше.

            dm < 0:
                свободной памяти стало больше.

        - max_mem_delta
            Максимальное абсолютное изменение памяти
            за один вызов функции.
    """

    # Размер кольцевого буфера.
    RAM_SAMPLING = 60

    def __init__(self):

        self.tasks = {}

        free = gc.mem_free()

        self.mem_min = free
        self.mem_max = free

        # Кольцевой буфер выборки свободной памяти
        self.samples = [0] * self.RAM_SAMPLING
        self.sample_pos = 0

        self._report = {
            "ram_free": 0,
            "ram_alloc": 0,
            "ram_min": 0,
            "ram_max": 0,
            "ram_free_avg": 0,
            "tasks": {}
        }

    @staticmethod
    def _new_task_stat():
        """
        Создать пустую статистику задачи.
        """
        return {
            "calls": 0,
            "total_us": 0,
            "max_runtime_us": 0,
            "mem_delta": 0,
            "max_mem_delta": 0
        }

    def profile(self, name, func, *args):
        """
        Профилировать выполнение корутины.
        """

        async def wrapper():

            t0 = time.ticks_us()
            m0 = gc.mem_free()

            await func(*args)

            dt = time.ticks_diff(
                time.ticks_us(),
                t0
            )

            dm = m0 - gc.mem_free()

            stat = self.tasks.get(name)

            if stat is None:
                stat = self._new_task_stat()

                self.tasks[name] = stat

            stat["calls"] += 1
            stat["total_us"] += dt

            if dt > stat["max_runtime_us"]:
                stat["max_runtime_us"] = dt

            stat["mem_delta"] += dm

            # Максимальное абсолютное изменение памяти
            if abs(dm) > stat["max_mem_delta"]:
                stat["max_mem_delta"] = abs(dm)

        return wrapper()

    async def sampler(self, bus, profiler):
        """
        Периодическая выборка свободной памяти.

        Заполняет кольцевой буфер фиксированного размера,
        не создавая новых объектов во время работы.
        """

        async def sampling_step():

            free = gc.mem_free()

            if free < self.mem_min:
                self.mem_min = free

            if free > self.mem_max:
                self.mem_max = free

            self.samples[self.sample_pos] = free

            self.sample_pos = (
                self.sample_pos + 1
            ) % self.RAM_SAMPLING

            await asyncio.sleep(1)

        while True:
            await self.profile(
                "ram_sampling",
                sampling_step
            )

    def get_samples(self):
        """
        Возвращает выборку памяти
        в хронологическом порядке.
        """

        pos = self.sample_pos

        return (
            self.samples[pos:]
            + self.samples[:pos]
        )

    def report(self):
        """
        Получить отчёт профилировщика.

        - ram_free
            Значение свободной память в текущий момент.

        - ram_alloc
            Значение занятой память в текущий момент.

        - ram_min / ram_max
            Минимальное и максимальное значения свободной памяти
            за все время работы устройства.

        - ram_free_avg
            Среднее значение свободной памяти, накопленное в кольцевом
            буфере за определенное время работы устройства (определяется,
            исходя из размера буфера и длительности одной итерации
            основного цикла супервизора).

        Task:
            - calls
                Количество выполненных вызовов профилируемой функции или
                шага задачи. Показывает, сколько раз задача была выполнена
                за время работы устройства.

            - avg_runtime_us
                Среднее время выполнения задачи от запуска до завершения,
                включая ожидания await.
                Вычисляется как: total_us / calls

                Это не чистое время работы CPU, а полное время выполнения
                корутины (wall-clock time), включая все операции await.

            - max_runtime_us
                Максимальное время выполнения одного вызова в микросекундах.

            - mem_total
                Суммарное изменение свободной памяти за все вызовы задачи.

                Положительное значение mem_total > 0 означает, что задача
                в целом потребляет память.

                Отрицательное значение mem_total < 0 означает, что за время
                выполнения задачи памяти освобождается больше, чем выделяется.

                Это накопительный показатель и не отражает текущее
                потребление памяти задачей.

            - mem_peak
                Максимальное абсолютное изменение свободной памяти за один
                вызов задачи. Показывает наиболее "тяжёлый" по памяти запуск
                функции.
        """

        self._report["ram_free"] = gc.mem_free()
        self._report["ram_alloc"] = gc.mem_alloc()
        self._report["ram_min"] = self.mem_min
        self._report["ram_max"] = self.mem_max
        self._report["ram_free_avg"] = \
            (sum(self.samples) // self.RAM_SAMPLING) if self.samples[self.RAM_SAMPLING-1] != 0 else -1

        for name, stat in self.tasks.items():

            report = self._report["tasks"].get(name)

            if report is None:

                report = {
                    "calls": 0,
                    "avg_runtime_us": 0,
                    "max_runtime_us": 0,
                    "mem_total": 0,
                    "mem_peak": 0
                }

                self._report["tasks"][name] = report

            report["calls"] = stat["calls"]

            report["avg_runtime_us"] = (
                stat["total_us"] // stat["calls"]
                if stat["calls"]
                else 0
            )

            report["max_runtime_us"] = (
                stat["max_runtime_us"]
            )

            report["mem_total"] = (
                stat["mem_delta"]
            )

            report["mem_peak"] = (
                stat["max_mem_delta"]
            )

        return self._report

    def reset(self, name=None, reset_memory=False):
        """
        Сброс статистики.

        Args:
            name:
                Имя задачи.

                None:
                    сбросить статистику всех задач.

            reset_memory:
                Сбросить также статистику памяти
                и кольцевой буфер выборки.
        Returns:
            True:
                Сброс выполнен.

            False:
                Указанная задача не найдена.
        """

        #
        # Сброс всех задач
        #
        if name is None:

            self.tasks.clear()

            self._report["tasks"].clear()

            if reset_memory:
                free = gc.mem_free()

                self.mem_min = free
                self.mem_max = free

                self.samples = [0] * self.RAM_SAMPLING

                self.sample_pos = 0

            return True

        #
        # Сброс одной задачи
        #
        if name not in self.tasks:
            return False

        self.tasks[name] = self._new_task_stat()

        if name in self._report["tasks"]:
            del self._report["tasks"][name]

        return True