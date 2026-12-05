import asyncio
from machine import SPI, Pin

from uvoxio.core.service import Service
from example_app.drivers.mfrc522 import MFRC522


class ReaderService(Service):

    SLEEP = 50

    def __init__(self, **kwargs):

        super().__init__(**kwargs)

        self.spi = None
        self.cs = None
        self.reader = None

    async def initialize(self):

        if self.debug: print("Starting reader service.")

        spi_config = self.config.get("spi", {})

        if self.spi is None:
            self.spi = SPI(
                spi_config.get("id", 1),
                baudrate=spi_config.get("baudrate", 2_000_000),
                polarity=spi_config.get("polarity", 0),
                phase=spi_config.get("phase", 0),
                sck=Pin(spi_config.get("sck", 6)),
                mosi=Pin(spi_config.get("mosi", 7)),
                miso=Pin(spi_config.get("miso", 2))
            )
        else:
            self.spi.deinit()
            self.spi.init()

        if self.cs is None:
            self.cs = Pin(spi_config.get("Pin", 3), Pin.OUT, value=1)

        asyncio.sleep_ms(100)

        self.reader = MFRC522(
            spi=self.spi,
            cs=self.cs
        )

        await self.reader.start()

        return True

    async def step(self):

        card = await self.reader.read(string_uid=True)

        if card:
            self.bus.push(self.bus.EVT_CARD_IN, card)
