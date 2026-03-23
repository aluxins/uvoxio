import uasyncio as asyncio


class EventBus:

    def __init__(self):
        self.subscribers = {}

    def subscribe(self, event, queue):

        if event not in self.subscribers:
            self.subscribers[event] = []

        self.subscribers[event].append(queue)

    async def publish(self, event, data=None):

        if event in self.subscribers:

            for q in self.subscribers[event]:
                await q.put((event, data))