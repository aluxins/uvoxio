import asyncio
import time


class Service:
    """
    Базовый класс сервиса.

    Жизненным циклом сервиса управляет Supervisor.

    Сервис не создает asyncio.Task самостоятельно.
    """

    # Пауза в ms между вызовами step().
    SLEEP = 0

    # Требуемые сервисы.
    DEPENDS = ()

    # Автоматически перезапускать после аварийного завершения.
    AUTO_RESTART = True

    # Максимальное количество перезапусков подряд.
    MAX_RESTARTS = 10

    # Сервис-координатор, который вызывает методы других сервисов.
    COORDINATOR = False

    def __init__(
            self,
            bus=None,
            profiler=None,
            config=None,
            settings=None,
            params=None,
            debug=False
    ):

        self.service = None
        self.bus = bus
        self.profiler = profiler
        self.config = config # Неизменяемые параметры сервиса, заданные в коде
        self.settings = settings # Изменяемые настройки, хранящиеся во Flash
        self.params = params # Текущие динамические параметры устройства в RAM
        self.debug = debug

        self._state = ServiceState.STOPPED

        self.started_at = None
        self.restart_count = 0
        self.last_error = None

        self._info = {
            "name": self.__class__.__name__,
            "depends": self.DEPENDS,
            "state": 0,
            "uptime": 0,
            "restarts": 0,
            "last_error": None,
        }

    async def initialize(self):
        """
        Вызывается один раз перед запуском цикла.
        """
        pass

    async def shutdown(self):
        """
        Освобождение ресурсов.

        Вызывается перед остановкой сервиса.
        """
        pass

    async def step(self):
        """
        Один цикл работы сервиса.

        Обязателен к переопределению.
        """
        raise NotImplementedError

    async def run(self):
        """
        Главный цикл сервиса.

        Обычно НЕ переопределяется.
        """

        self._state = ServiceState.STARTING
        self.started_at = time.time()

        await self.initialize()

        self._state = ServiceState.RUNNING

        try:

            while True:

                await self.profiler.profile(
                    self.__class__.__name__,
                    self.step
                )

                await self.sleep()

                if self.SLEEP:
                    await asyncio.sleep_ms(self.SLEEP)

        finally:

            self._state = ServiceState.STOPPING

            await self.shutdown()

            self._state = ServiceState.STOPPED

    async def sleep(self):
        """
        Дополнительная пауза между вызовами step(),
        которую может вызвать сервис.
        Может использоваться для динамической паузы.
        """
        pass

    async def rebooting(self):
        """
        Вызывается перед перезапуском устройства.
        """
        pass

    def reboot(self):
        """
        Устройство необходимо перезапустить.
        """

        self._state = ServiceState.REBOOT_NEEDED

    @property
    def uptime(self):

        if self.started_at is None:
            return 0

        return time.time() - self.started_at

    @property
    def info(self):
        """
        Информация о сервисе.
        """

        return self._info

    def _update_info(self):

        self._info["state"] = self._state
        self._info["uptime"] = self.uptime
        self._info["restarts"] = self.restart_count
        self._info["last_error"] = self.last_error

    @property
    def state(self):
        return self._state

    @property
    def depends(self):
        return self.DEPENDS

    @property
    def ready(self):
        """
        Готовность сервиса.
        """

        return self.state == ServiceState.RUNNING

    @property
    def reboot_needed(self):
        """
        Требуется перезагрузка устройства.
        """

        return self.state == ServiceState.REBOOT_NEEDED

class ServiceState:

    STOPPED  = 0

    STARTING = 1

    RUNNING  = 2

    STOPPING = 3

    FAILED   = 4

    REBOOT_NEEDED = 5