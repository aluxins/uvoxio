import uasyncio as asyncio
import gc
import machine
from core.profiler import Profiler


class Supervisor:
    """
    Супервизор.

    Регистрирует, запускает асинхронные задачи.
    Следит за состоянием задач - перезапускает в
    случае падения.

    Контролирует состояние RAM - оптимизирует и
    запускает сборщик мусора при необходимости.
    Создает объект watchdog timer для контроля
    зависших  задач.

    Устройство будет перезагружено, когда время
    работы асинхронной задачи превысит значение,
    указанное в timeout (ms).

    Example::

    sup = Supervisor(bus, timeout=5000, debug=False)

    async def main():

        # Registering Tasks.
        sup.register("task_1", service, bus, arg_1, arg_2, ...)
        sup.register("task_2", service, bus, arg_1, arg_2, ...)

        await asyncio.create_task(sup.run())

    if __name__ == "__main__":
    asyncio.run(main())

    """

    # Минимальный объем оперативной памяти для запуска сборщика мусора.
    MIN_RAM = 25000

    # Временная задержка итераций основного цикла супервизора.
    SLEEP = 3

    # Минимальный прирост выделенной памяти между запусками GC.
    # Не позволяет сборщику мусора запускаться слишком часто, чтобы избежать GC storm.
    MIN_STEP_GC = 8192

    def __init__(self, bus, timeout=5000, debug=False):
        self.debug = debug
        self.tasks = {}
        self.wdt = machine.WDT(timeout=timeout) if not self.debug else None
        self._bus = bus
        self._profiler = Profiler()

    def register(self, name, func, *args):

        self.start(name, func, *args)

    def start(self, name, coro_factory, *args):

        self.stop(name)

        task_args = (self._bus, self._profiler) + args

        self.tasks[name] = {
            "factory": coro_factory,
            "args": task_args,
            "task": self._create_task(coro_factory, *task_args)
        }

    def stop(self, name):

        item = self.tasks.get(name)

        if item:
            item["task"].cancel()

    def restart(self, name):

        self.stop(name)

        item = self.tasks.get(name)

        if item:
            item["task"] = self._create_task(item["factory"], *item["args"])

    def _create_task(self, coro_factory, *args):
        return asyncio.create_task(coro_factory(*args))

    async def run(self):
        counter = 0

        self.register("ram_sampling", self._profiler.sampler)

        while True:

            counter += 1

            free = gc.mem_free()

            # Запуск сборщика мусора.
            if free < self.MIN_RAM:
                if self.debug: print(f"LOW RAM < {free}")
                gc.collect()
                await asyncio.sleep_ms(0)

            # Порог автоматического запуска сборщика мусора.
            if counter >= 5:
                self._tune_gc()
                counter = 0

                # Отчет профилировщика.
                report = self._profiler.report()
                self._bus.push(self._bus.EVT_PROFILER_REPORT, report)
                if self.debug: print(
                    "Tasks:", [f'{k}: ' + str(not self.tasks[k]["task"].done()) for k in self.tasks],
                    "\r\nProfiler", report,
                    "\r\nRAM", self._profiler.get_samples()
                )

            # Проверка работы асинхронных задач и перезапуск в случае остановки.
            for name, item in self.tasks.items():

                if item["task"].done():

                    if self.debug: print("Restart task", name)

                    self.restart(name)

                    await asyncio.sleep_ms(0)

            if self.wdt:
                self.wdt.feed()

            await asyncio.sleep(self.SLEEP)


    def _tune_gc(self):
        """
        Адаптивная настройка порога автоматического запуска
        сборщика мусора.

        В MicroPython GC может запускаться слишком часто при
        нехватке памяти, что приводит к так называемому "GC storm"
        - частым паузам на сборку мусора и нестабильным задержкам
        выполнения задач.

        Алгоритм:
        1. Получает текущий объём занятой и свободной памяти.
        2. Вычисляет новый порог GC как:
               allocated_memory + max(free_memory / 4, MIN_STEP_GC)
        3. Если свободной памяти много, GC будет запускаться реже.
        4. Если свободной памяти мало, используется минимальный
        шаг MIN_STEP_GC, чтобы избежать слишком частых запусков GC.

        Такой подход позволяет:
        - уменьшить фрагментацию памяти;
        - снизить вероятность Out Of Memory;
        - избежать GC storm;
        - сделать работу uasyncio-сервисов более предсказуемой.
        """

        free = gc.mem_free()
        alloc = gc.mem_alloc()

        # Следующий GC будет запущен после выделения дополнительной памяти:
        # либо 25% от свободной памяти, либо минимум min_step байт.
        threshold = alloc + max(free // 4, self.MIN_STEP_GC)

        gc.threshold(threshold)