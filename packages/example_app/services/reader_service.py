from uvoxio.core.service import Service


class ReaderService(Service):

    SLEEP = 50

    def __init__(self, reader, **kwargs):

        super().__init__(**kwargs)
        self.reader = reader

    async def initialize(self):

        if self.debug: print("Starting reader service.")

        await self.reader.start()

    async def step(self):

        card = await self.reader.read(string_uid=True)

        if card:
            self.bus.push(self.bus.EVT_CARD_IN, card)
