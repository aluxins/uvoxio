import uasyncio as asyncio

class Queue:

    def __init__(self, maxsize=10, debug=False):
        self.q = []
        self.maxsize = maxsize
        self.debug = debug

    async def put(self, item):

        while len(self.q) >= self.maxsize:
            await asyncio.sleep_ms(10)
            if self.debug: print(f"Max items Queue > {self.maxsize}")

        self.q.append(item)

    async def get(self):

        while not self.q:
            await asyncio.sleep_ms(10)

        return self.q.pop(0)

    async def size(self):
        return len(self.q)