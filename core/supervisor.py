import uasyncio as asyncio
import gc
import machine

from core.base_settings import BaseSettings
from core.parameter_buffer import ParameterBuffer
from core.profiler import Profiler
from core.service import Service
from app.config import CONFIG


class Supervisor:
    """
    Супервизор.

    Регистрирует и запускает асинхронные задачи.

    Следит за состоянием задач и перезапускает
    их в случае остановки.

    Контролирует состояние RAM и запускает
    сборщик мусора при необходимости.

    Настраивает автоматический порог GC.

    Создает watchdog timer для контроля
    зависания системы.

    Устройство будет перезагружено, если watchdog
    не будет обслужен в течение timeout.
    """

    # Минимальный объем свободной RAM,
    # при котором выполняется принудительный GC.
    MIN_RAM = 12 * 1024

    # Период основного цикла Supervisor, сек.
    SLEEP = 3

    # Минимальный объем новых аллокаций до
    # автоматического запуска GC.
    #
    # Ограничивает слишком частые автоматические
    # сборки мусора.
    MIN_STEP_GC = 8192

    # Пороговое значение, при достижении которого
    # автоматически вызывается gc.collect().
    GC_THRESHOLD = 16 * 1024

    def __init__(
        self,
        bus,
        settings: BaseSettings,
        params: ParameterBuffer,
        timeout=5000,
        debug=False,
        auto_threshold = False
    ):

        self._bus = bus
        self._settings = settings
        self._params = params
        self._auto_threshold = auto_threshold
        self.debug = debug

        self.services = {}

        self.wdt = (
            machine.WDT(timeout=timeout)
            if not self.debug
            else None
        )

        self._profiler = Profiler()

        self._reboot = False

        gc.threshold(self.GC_THRESHOLD)

    def register(self, service_class, *args):
        """
        Регистрация сервиса.

        Args:
            service_class: Service class
        """

        name = service_class.__name__

        service = service_class(
            *args,
            bus=self._bus,
            profiler=self._profiler,
            config=CONFIG.get(name, {}),
            settings=self._settings,
            params=self._params,
            debug=self.debug
        )

        if service.COORDINATOR:
            service.service = self.service

        self.services[name] = {

            "service": service,

            "task": None
        }

    def _dependencies_ready(self, service):
        """
        Проверка зависимостей.
        """

        for dep in service.DEPENDS:

            if not self.services[dep]["service"].ready:
                if self.debug: print(f"The '{service.__class__.__name__}' service is waiting for '{dep}' dependency.")
                return False

        return True

    def service(self, name) -> Service | None:
        """
        Получить сервис.
        """

        item = self.services.get(name)

        if item:
            return item["service"]

        return None

    def stop(self, name):

        item = self.services.get(name)

        if item:
            item["task"].cancel()

    def restart(self, name):

        self.stop(name)

        item = self.services.get(name)

        if item:

            self._start(item)

    async def run(self):

        counter = 0

        while True:

            counter += 1

            #
            # Проверка свободной RAM.
            #
            free = gc.mem_free()

            #
            # Принудительный запуск GC.
            #
            # Само решение принимает Supervisor,
            # а Profiler выполняет gc.collect()
            # и одновременно собирает статистику.
            #
            if free < self.MIN_RAM:

                if self.debug:
                    print(
                        "LOW RAM <",
                        free
                    )

                self._profiler.collect_gc()

                if self._auto_threshold:
                    self._tune_gc()

                await asyncio.sleep_ms(0)

            #
            # Формирование отчета Profiler каждые N циклов.
            #
            if counter >= 5:

                counter = 0

                report = (
                    self._profiler.report()
                )

                self._bus.push(
                    self._bus.EVT_PROFILER_REPORT,
                    report
                )

                if self.debug:
                    print(
                        "Tasks:", [f'{k}: ' + str(not self.services[k]["task"].done()) for k in self.services],
                        "\r\nProfiler", report,
                        "\r\nRAM", self._profiler.get_samples()
                    )

            #
            # Запуск задач.
            #
            for item in self.services.values():

                if item["task"] is not None:
                    continue

                self._start(item)

            #
            # Проверка состояния задач.
            #
            for name, item in self.services.items():

                if item["task"] is not None and item["task"].done():

                    if self.debug:
                        print(
                            "Restart task",
                            name
                        )

                    self.restart(name)

                    await asyncio.sleep_ms(10)

                if item["service"].reboot_needed:
                    self._reboot = True

            #
            # Перезапуск устройства.
            #
            if self._reboot:

                if self.debug: print("Rebooting the device.")

                for name, item in self.services.items():
                    await item["service"].rebooting()

                await asyncio.sleep_ms(10)

                machine.reset()

            #
            # Watchdog.
            #
            if self.wdt:
                self.wdt.feed()

            await asyncio.sleep(
                self.SLEEP
            )

    def _start(self, item):

        service = item["service"]

        if self._dependencies_ready(service):

            item["task"] = asyncio.create_task(
                service.run()
            )

    def _tune_gc(self):
        """
        Адаптивная настройка порога автоматического
        запуска Garbage Collector если auto_threshold=True.

        Алгоритм:

            1. Получаем текущий объем занятой
               и свободной памяти.

            2. Вычисляем следующий порог:

               alloc + max(
                   free // 4,
                   MIN_STEP_GC
               )

            3. Если свободной памяти много,
               GC запускается реже.

            4. При малом количестве RAM минимальный
               шаг ограничивается MIN_STEP_GC.

        Это позволяет снизить вероятность слишком
        частых автоматических запусков GC.
        """

        free = gc.mem_free()
        alloc = gc.mem_alloc()

        threshold = (
            alloc
            + max(
                free // 4,
                self.MIN_STEP_GC
            )
        )

        gc.threshold(threshold)