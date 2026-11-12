import gc
import time


class Profiler:
    """
    Профилировщик асинхронных задач, памяти и Garbage Collector.

    Статистика задач:

        calls
            Количество выполненных вызовов.

        total_us
            Суммарное wall-clock время выполнения.

        max_runtime_us
            Максимальное время одного вызова.

        mem_delta
            Накопленное изменение свободной памяти.

            dm > 0:
                свободной памяти стало меньше.

            dm < 0:
                свободной памяти стало больше.

        max_mem_delta
            Максимальное абсолютное изменение свободной памяти
            за один вызов.

    Статистика GC относится только к принудительным вызовам
    gc.collect(), выполненным через collect_gc().

    Автоматические сборки GC, инициированные MicroPython через
    gc.threshold(), непосредственно отследить невозможно.
    """

    # Размер кольцевого буфера выборки свободной памяти.
    RAM_SAMPLING = 60

    # Шаг выборки свободной памяти в ms.
    SAMPLING_STEP = 1_000

    def __init__(self):

        self.tasks = {}

        free = gc.mem_free()

        #
        # RAM statistics
        #
        self.mem_min = free
        self.mem_max = free

        # Кольцевой буфер выборки свободной памяти.
        self.samples = [0] * self.RAM_SAMPLING
        self.sample_pos = 0
        self.sample_time = time.ticks_ms()

        #
        # GC statistics
        #
        self.gc_calls = 0

        self.gc_total_us = 0
        self.gc_max_us = 0

        self.gc_reclaimed_total = 0
        self.gc_reclaimed_max = 0

        self.gc_before_min = free

        self.gc_last_before = free
        self.gc_last_after = free
        self.gc_last_reclaimed = 0
        self.gc_last_us = 0

        #
        # Объект отчета переиспользуется, чтобы report()
        # не создавал каждый раз новый большой словарь.
        #
        self._report = {
            "timestamp": time.time(),
            "ram_free": 0,
            "ram_alloc": 0,
            "ram_min": 0,
            "ram_max": 0,
            "ram_free_avg": 0,

            "gc": {
                "calls": 0,

                "last_us": 0,
                "avg_us": 0,
                "max_us": 0,

                "last_before": 0,
                "last_after": 0,

                "last_reclaimed": 0,
                "reclaimed_avg": 0,
                "reclaimed_max": 0,

                "before_min": 0,
                "threshold": 0,
            },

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

    async def profile(self, name, func, *args):
        """
        Профилировать выполнение корутины.
        """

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
        # за один вызов.
        abs_dm = abs(dm)

        if abs_dm > stat["max_mem_delta"]:
            stat["max_mem_delta"] = abs_dm

        # Выборка свободной памяти.
        if time.ticks_diff(
            time.ticks_ms(),
            self.sample_time
        ) >= self.SAMPLING_STEP:
            await self.sampling()

    def collect_gc(self):
        """
        Выполнить принудительный gc.collect()
        с измерением его работы.

        Метод предназначен для Supervisor.

        Измеряется:

            calls
                Количество принудительных запусков GC.

            before
                Свободная память непосредственно перед GC.

            after
                Свободная память непосредственно после GC.

            reclaimed
                Изменение свободной памяти:

                    after - before

                Обычно положительное значение означает количество
                памяти, возвращенной сборщиком мусора.

            time
                Время выполнения gc.collect().
        """

        before = gc.mem_free()

        t0 = time.ticks_us()

        gc.collect()

        dt = time.ticks_diff(
            time.ticks_us(),
            t0
        )

        after = gc.mem_free()

        reclaimed = after - before

        #
        # Количество запусков.
        #
        self.gc_calls += 1

        #
        # Время GC.
        #
        self.gc_total_us += dt

        if dt > self.gc_max_us:
            self.gc_max_us = dt

        #
        # Освобожденная память.
        #
        self.gc_reclaimed_total += reclaimed

        if reclaimed > self.gc_reclaimed_max:
            self.gc_reclaimed_max = reclaimed

        #
        # Минимальная свободная память непосредственно
        # перед ручным запуском GC.
        #
        if before < self.gc_before_min:
            self.gc_before_min = before

        #
        # Последний запуск GC.
        #
        self.gc_last_before = before
        self.gc_last_after = after
        self.gc_last_reclaimed = reclaimed
        self.gc_last_us = dt

    async def sampling(self):
        """
        Периодическая выборка свободной памяти.

        Заполняет кольцевой буфер фиксированного размера,
        не создавая новых объектов во время работы.
        """

        free = gc.mem_free()
        self.sample_time = time.ticks_ms()

        if free < self.mem_min:
            self.mem_min = free

        if free > self.mem_max:
            self.mem_max = free

        self.samples[self.sample_pos] = free

        self.sample_pos = (
            self.sample_pos + 1
        ) % self.RAM_SAMPLING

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
        Получить отчет профилировщика.

        RAM:

            ram_free
                Текущий объем свободной памяти.

            ram_alloc
                Текущий объем занятой памяти.

            ram_min
                Минимальный объем свободной памяти
                за время наблюдения.

            ram_max
                Максимальный объем свободной памяти
                за время наблюдения.

            ram_free_avg
                Среднее значение свободной памяти
                в кольцевом буфере.

        GC:

            calls
                Количество ручных gc.collect(),
                выполненных Supervisor.

            last_us
                Время последнего GC.

            avg_us
                Среднее время GC.

            max_us
                Максимальное время GC.

            last_before
                Свободная память перед последним GC.

            last_after
                Свободная память после последнего GC.

            last_reclaimed
                Сколько памяти вернул последний GC.

            reclaimed_avg
                Средний объем памяти, возвращаемый GC.

            reclaimed_max
                Максимальный объем памяти,
                возвращенный одним GC.

            before_min
                Минимальное значение свободной памяти,
                наблюдавшееся непосредственно перед GC.

            threshold
                Текущий автоматический порог GC.

        Tasks:

            calls
                Количество вызовов.

            avg_runtime_us
                Среднее wall-clock время выполнения.

            max_runtime_us
                Максимальное wall-clock время выполнения.

            mem_total
                Накопленное изменение свободной памяти.

            mem_peak
                Максимальное абсолютное изменение памяти
                за один вызов.
        """

        self._report["timestamp"] = time.time()

        #
        # RAM
        #
        self._report["ram_free"] = gc.mem_free()
        self._report["ram_alloc"] = gc.mem_alloc()

        self._report["ram_min"] = self.mem_min
        self._report["ram_max"] = self.mem_max

        self._report["ram_free_avg"] = (
            sum(self.samples) // self.RAM_SAMPLING
            if self.samples[self.RAM_SAMPLING - 1] != 0
            else -1
        )

        #
        # GC
        #
        gc_report = self._report["gc"]

        gc_report["calls"] = self.gc_calls

        gc_report["last_us"] = (
            self.gc_last_us
        )

        gc_report["avg_us"] = (
            self.gc_total_us // self.gc_calls
            if self.gc_calls
            else 0
        )

        gc_report["max_us"] = (
            self.gc_max_us
        )

        gc_report["last_before"] = (
            self.gc_last_before
        )

        gc_report["last_after"] = (
            self.gc_last_after
        )

        gc_report["last_reclaimed"] = (
            self.gc_last_reclaimed
        )

        gc_report["reclaimed_avg"] = (
            self.gc_reclaimed_total // self.gc_calls
            if self.gc_calls
            else 0
        )

        gc_report["reclaimed_max"] = (
            self.gc_reclaimed_max
        )

        gc_report["before_min"] = (
            self.gc_before_min
        )

        gc_report["threshold"] = (
            gc.threshold()
        )

        #
        # Tasks
        #
        for name, stat in self.tasks.items():

            task_report = (
                self._report["tasks"].get(name)
            )

            if task_report is None:

                task_report = {
                    "calls": 0,
                    "avg_runtime_us": 0,
                    "max_runtime_us": 0,
                    "mem_total": 0,
                    "mem_peak": 0
                }

                self._report["tasks"][name] = (
                    task_report
                )

            task_report["calls"] = (
                stat["calls"]
            )

            task_report["avg_runtime_us"] = (
                stat["total_us"] // stat["calls"]
                if stat["calls"]
                else 0
            )

            task_report["max_runtime_us"] = (
                stat["max_runtime_us"]
            )

            task_report["mem_total"] = (
                stat["mem_delta"]
            )

            task_report["mem_peak"] = (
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
                Сбросить также статистику RAM,
                кольцевой буфер и статистику GC.

        Returns:
            True:
                Сброс выполнен.

            False:
                Указанная задача не найдена.
        """

        #
        # Сброс всех задач.
        #
        if name is None:

            self.tasks.clear()
            self._report["tasks"].clear()

            if reset_memory:

                free = gc.mem_free()

                #
                # RAM
                #
                self.mem_min = free
                self.mem_max = free

                self.samples = (
                    [0] * self.RAM_SAMPLING
                )

                self.sample_pos = 0

                #
                # GC
                #
                self.gc_calls = 0

                self.gc_total_us = 0
                self.gc_max_us = 0

                self.gc_reclaimed_total = 0
                self.gc_reclaimed_max = 0

                self.gc_before_min = free

                self.gc_last_before = free
                self.gc_last_after = free
                self.gc_last_reclaimed = 0
                self.gc_last_us = 0

            return True

        #
        # Сброс одной задачи.
        #
        if name not in self.tasks:
            return False

        self.tasks[name] = (
            self._new_task_stat()
        )

        if name in self._report["tasks"]:
            del self._report["tasks"][name]

        return True