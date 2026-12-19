import uasyncio as asyncio

TASKS = {}


def create_task(name, coro):

    task = asyncio.create_task(coro)
    TASKS[name] = task

    return task


def tasks_status():

    result = {}

    for name, task in TASKS.items():
        result[name] = "running" if not task.done() else "done"

    return result