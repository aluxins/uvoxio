import uasyncio as asyncio
import gc
import machine

class Supervisor:

    def __init__(self, bus, profiler, timeout=5000, debug=False):
        self.debug = debug
        self.tasks = {}
        self.wdt = machine.WDT(timeout=timeout) if not self.debug else None
        self._bus = bus
        self._profiler = profiler

    def register(self, name, func, *args):
        #self.tasks[name] = asyncio.create_task(coro)
        task = asyncio.create_task(
            self._profiler.wrap(name, func)(*args)
        )
        self.tasks[name] = task

    def tune_gc(self):

        free = gc.mem_free()
        alloc = gc.mem_alloc()

        # минимум, чтобы избежать GC storm
        min_step = 8192

        threshold = alloc + max(free // 4, min_step)

        gc.threshold(threshold)

    async def run(self):
        counter = 0

        self.register("profiler", self._profiler.sampler, self._profiler)
        #asyncio.create_task(self._profiler.sampler())

        while True:

            counter += 1

            free = gc.mem_free()

            if free < 25000:
                if self.debug: print(f"LOW RAM < {free}")
                gc.collect()
                await asyncio.sleep_ms(0)

            if counter >= 5:
                self.tune_gc()
                counter = 0

                self._bus.push(self._bus.EVT_PROFILER_REPORT, self._profiler.report())
                if self.debug: print("Tasks:", [k for k in self.tasks], "\r\nProfiler", self._profiler.report())

            for name, task in self.tasks.items():

                if task.done():

                    if self.debug: print("Restart task", name)

                    await asyncio.sleep_ms(0)

                    self.tasks[name] = asyncio.create_task(task.coro)

            if self.wdt:
                self.wdt.feed()

            await asyncio.sleep(3)