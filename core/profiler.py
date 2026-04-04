import time
import gc
import uasyncio as asyncio


class Profiler:

    def __init__(self):

        self.tasks = {}

        self.mem_min = 10**9
        self.mem_max = 0

        self.samples = []

    # регистрация async задачи
    def wrap(self, name, coro_func):

        async def runner(*args, **kwargs):

            while True:

                t0 = time.ticks_us()
                m0 = gc.mem_free()

                await coro_func(*args, **kwargs)

                dt = time.ticks_diff(time.ticks_us(), t0)
                dm = m0 - gc.mem_free()

                stat = self.tasks.get(name)

                if not stat:
                    stat = {
                        "calls": 0,
                        "cpu_us": 0,
                        "max_us": 0,
                        "mem_delta": 0,
                        "max_mem_delta": 0,
                    }
                    self.tasks[name] = stat

                stat["calls"] += 1
                stat["cpu_us"] += dt

                if dt > stat["max_us"]:
                    stat["max_us"] = dt

                stat["mem_delta"] += dm

                if abs(dm) > stat["max_mem_delta"]:
                    stat["max_mem_delta"] = dm

                # важно для watchdog
                await asyncio.sleep_ms(0)

        return runner

    def profile(self, name, func, *args):

        async def wrapper():

            t0 = time.ticks_us()
            m0 = gc.mem_free()

            await func(*args)

            dt = time.ticks_diff(time.ticks_us(), t0)
            dm = m0 - gc.mem_free()

            stat = self.tasks.get(name)

            if not stat:
                stat = {
                    "calls": 0,
                    "cpu_us": 0,
                    "max_us": 0,
                    "mem_delta": 0,
                    "max_mem_delta": 0,
                }
                self.tasks[name] = stat

            stat["calls"] += 1
            stat["cpu_us"] += dt

            if dt > stat["max_us"]:
                stat["max_us"] = dt

            stat["mem_delta"] += dm

            if abs(dm) > stat["max_mem_delta"]:
                stat["max_mem_delta"] = dm

        return wrapper()

    # sampling памяти
    async def sampler(self, profiler):
        async def profiler_step():

            free = gc.mem_free()

            if free < self.mem_min:
                self.mem_min = free

            if free > self.mem_max:
                self.mem_max = free

            self.samples.append(free)

            if len(self.samples) > 60:
                self.samples.pop(0)

            await asyncio.sleep(1)

        while True:
            await profiler.profile("profiler", profiler_step)

    # отчёт
    def report(self):

        gc.collect()

        report = {
            "ram_free": gc.mem_free(),
            "ram_alloc": gc.mem_alloc(),
            "ram_min": self.mem_min,
            "ram_max": self.mem_max,
            "tasks": {}
        }

        for name, stat in self.tasks.items():

            avg = 0
            if stat["calls"]:
                avg = stat["cpu_us"] // stat["calls"]

            report["tasks"][name] = {
                "calls": stat["calls"],
                "avg_us": avg,
                "max_us": stat["max_us"],
                "mem_total": stat["mem_delta"],
                "mem_peak": stat["max_mem_delta"],
            }

        return report