import asyncio
import time


class Service:
    """
    Base service class.

    Supervisor manages the service lifecycle and creates an asyncio.Task.
    initialize() is called once before the main loop.
    """

    SLEEP = 0
    DEPENDS = []
    OPTIONAL_DEPENDS = []
    AUTO_RESTART = True
    MAX_RESTARTS = 10
    COORDINATOR = False

    # If True, Supervisor waits for memory to stabilize after starting this service
    # before starting the next service.
    STARTUP_HEAVY = False

    def __init__(
        self,
        bus=None,
        profiler=None,
        config=None,
        settings=None,
        params=None,
        logger=None,
        health=None,
        debug=False
    ):
        self.service = None
        self.supervisor = None
        self.bus = bus
        self.profiler = profiler
        self.config = config if config is not None else {}
        self.settings = settings
        self.params = params
        self._logger = logger
        self.health = health
        self.debug = debug

        self._state = ServiceState.STOPPED
        self.started_at = None
        self.restart_count = 0
        self.last_error = None

        self._pause_event = asyncio.Event()
        self._pause_event.set()

        self._info = {
            "name": self.__class__.__name__,
            "depends": self.DEPENDS,
            "state": ServiceState.STOPPED,
            "uptime": 0,
            "restarts": 0,
            "last_error": None,
        }

    async def initialize(self):
        """Prepare the service. Return False only on a fatal error."""
        return True

    async def shutdown(self):
        """Release resources before stopping the service."""
        return None

    async def step(self):
        raise NotImplementedError

    async def sleep(self):
        """Additional dynamic delay, if required by the service."""
        return None

    async def run(self):
        self._state = ServiceState.STARTING
        self.started_at = time.time()
        self.last_error = None

        try:
            initialized = await self.initialize()
            if initialized is False:
                raise RuntimeError("Service initialize() returned False")

            self._state = ServiceState.RUNNING

            while True:
                await self._wait_if_paused()

                if self.profiler is not None:
                    await self.profiler.profile(
                        self.__class__.__name__,
                        self.step
                    )
                else:
                    await self.step()

                await self.sleep()

                if self.SLEEP:
                    await asyncio.sleep_ms(self.SLEEP)

        except Exception as exc:
            self.last_error = repr(exc)
            self._state = ServiceState.FAILED
            raise

        finally:
            previous_state = self._state
            self._state = ServiceState.STOPPING

            try:
                await self.shutdown()
            except Exception as exc:
                if self.last_error is None:
                    self.last_error = "shutdown: " + repr(exc)
                if self.debug:
                    print("Service shutdown error:", self.__class__.__name__, exc)
                self._state = ServiceState.FAILED
            else:
                # Do not overwrite FAILED if the error occurred in the main loop.
                if previous_state != ServiceState.FAILED:
                    self._state = ServiceState.STOPPED

    async def rebooting(self):
        """Called by Supervisor before a hardware reboot."""
        return None

    def reboot(self):
        self._state = ServiceState.REBOOT_NEEDED

    def pause(self):
        self._pause_event.clear()

    def resume(self):
        self._pause_event.set()

    async def _wait_if_paused(self):
        if not self._pause_event.is_set():
            self._state = ServiceState.PAUSED
            await self._pause_event.wait()
            self._state = ServiceState.RUNNING

    def logger(self, message):
        """Compatible service logging interface."""
        if self.debug:
            print(message)

        if self._logger is not None:
            try:
                self._logger.append(message)
            except Exception as exc:
                if self.debug:
                    print("Logger error:", exc)

    @property
    def uptime(self):
        if self.started_at is None:
            return 0
        return time.time() - self.started_at

    @property
    def info(self):
        self._update_info()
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
        # RUNNING or PAUSED indicates that initialize() completed successfully.
        return self._state == ServiceState.RUNNING or self._state == ServiceState.PAUSED

    @property
    def reboot_needed(self):
        return self._state == ServiceState.REBOOT_NEEDED


class ServiceState:
    STOPPED = 0
    STARTING = 1
    RUNNING = 2
    STOPPING = 3
    FAILED = 4
    REBOOT_NEEDED = 5
    PAUSED = 6
