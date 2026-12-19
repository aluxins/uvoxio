import gc
import time


class Profiler:
    """
    Profiler for tasks, the MicroPython heap, and manual GC runs.

    “runtime” is the time between entering and exiting a coroutine, so it
    includes waiting time and the time when the CPU was performing other tasks.
    "mem_delta" is the change in globally available heap during this interval,
    not the exact memory consumption of an individual task.
    """

    RAM_SAMPLING = 60
    SAMPLING_STEP = 1000

    def __init__(self):
        self.tasks = {}

        free = gc.mem_free()
        self.mem_min = free
        self.mem_max = free

        self.samples = [0] * self.RAM_SAMPLING
        self.sample_pos = 0
        self.sample_count = 0
        self.sample_time = time.ticks_ms()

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
        return {
            "calls": 0,
            "total_us": 0,
            "max_runtime_us": 0,
            "mem_delta": 0,
            "max_mem_delta": 0,
            "errors": 0,
        }

    async def profile(self, name, func, *args):
        t0 = time.ticks_us()
        m0 = gc.mem_free()
        failed = False

        try:
            await func(*args)
        except BaseException:
            failed = True
            raise
        finally:
            dt = time.ticks_diff(time.ticks_us(), t0)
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
            abs_dm = abs(dm)
            if abs_dm > stat["max_mem_delta"]:
                stat["max_mem_delta"] = abs_dm

            if failed:
                stat["errors"] += 1

            if time.ticks_diff(time.ticks_ms(), self.sample_time) >= self.SAMPLING_STEP:
                self.sampling()

    def collect_gc(self):
        before = gc.mem_free()
        t0 = time.ticks_us()
        gc.collect()
        dt = time.ticks_diff(time.ticks_us(), t0)
        after = gc.mem_free()
        reclaimed = after - before

        self.gc_calls += 1
        self.gc_total_us += dt
        if dt > self.gc_max_us:
            self.gc_max_us = dt

        self.gc_reclaimed_total += reclaimed
        if reclaimed > self.gc_reclaimed_max:
            self.gc_reclaimed_max = reclaimed

        if before < self.gc_before_min:
            self.gc_before_min = before

        self.gc_last_before = before
        self.gc_last_after = after
        self.gc_last_reclaimed = reclaimed
        self.gc_last_us = dt

    def sampling(self):
        free = gc.mem_free()
        self.sample_time = time.ticks_ms()

        if free < self.mem_min:
            self.mem_min = free
        if free > self.mem_max:
            self.mem_max = free

        self.samples[self.sample_pos] = free
        self.sample_pos = (self.sample_pos + 1) % self.RAM_SAMPLING

        if self.sample_count < self.RAM_SAMPLING:
            self.sample_count += 1

    def get_samples(self):
        """
        A copy of the filled part of the ring buffer in chronological order.
        """
        if self.sample_count == 0:
            return []

        if self.sample_count < self.RAM_SAMPLING:
            start = 0
            end = self.sample_count
            return self.samples[start:end]

        pos = self.sample_pos
        return self.samples[pos:] + self.samples[:pos]

    def report(self):
        report = self._report
        report["timestamp"] = time.time()
        report["ram_free"] = gc.mem_free()
        report["ram_alloc"] = gc.mem_alloc()
        report["ram_min"] = self.mem_min
        report["ram_max"] = self.mem_max

        if self.sample_count:
            total = 0
            for index in range(self.sample_count):
                total += self.samples[index]
            report["ram_free_avg"] = total // self.sample_count
        else:
            report["ram_free_avg"] = -1

        gc_report = report["gc"]
        gc_report["calls"] = self.gc_calls
        gc_report["last_us"] = self.gc_last_us
        gc_report["avg_us"] = self.gc_total_us // self.gc_calls if self.gc_calls else 0
        gc_report["max_us"] = self.gc_max_us
        gc_report["last_before"] = self.gc_last_before
        gc_report["last_after"] = self.gc_last_after
        gc_report["last_reclaimed"] = self.gc_last_reclaimed
        gc_report["reclaimed_avg"] = self.gc_reclaimed_total // self.gc_calls if self.gc_calls else 0
        gc_report["reclaimed_max"] = self.gc_reclaimed_max
        gc_report["before_min"] = self.gc_before_min

        try:
            gc_report["threshold"] = gc.threshold()
        except Exception:
            gc_report["threshold"] = -1

        task_reports = report["tasks"]
        for name, stat in self.tasks.items():
            task_report = task_reports.get(name)
            if task_report is None:
                task_report = {
                    "calls": 0,
                    "avg_runtime_us": 0,
                    "max_runtime_us": 0,
                    "mem_total": 0,
                    "mem_peak": 0,
                    "errors": 0,
                }
                task_reports[name] = task_report

            calls = stat["calls"]
            task_report["calls"] = calls
            task_report["avg_runtime_us"] = stat["total_us"] // calls if calls else 0
            task_report["max_runtime_us"] = stat["max_runtime_us"]
            task_report["mem_total"] = stat["mem_delta"]
            task_report["mem_peak"] = stat["max_mem_delta"]
            task_report["errors"] = stat["errors"]

        return report

    def reset(self, name=None, reset_memory=False):
        if name is None:
            self.tasks.clear()
            self._report["tasks"].clear()

            if reset_memory:
                free = gc.mem_free()
                self.mem_min = free
                self.mem_max = free

                for index in range(self.RAM_SAMPLING):
                    self.samples[index] = 0
                self.sample_pos = 0
                self.sample_count = 0
                self.sample_time = time.ticks_ms()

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

        if name not in self.tasks:
            return False

        self.tasks[name] = self._new_task_stat()
        self._report["tasks"].pop(name, None)
        return True
