from machine import Pin

from uvoxio.core.service import Service
from uvoxio.lib.blinky import Blinky


class BlinkyService(Service):

    SLEEP = 5

    def __init__(self, **kwargs):

        super().__init__(**kwargs)

        self.led = None
        self.blinky = None

    async def initialize(self):

        if self.debug: print("Starting blinky service.")

        if self.led is None:
            self.led = Pin(self.config.get("gpio_pin", 8), Pin.OUT, value=1)

        self.blinky = Blinky(
            self.led,
            self.config.get("list", {"default": [0, 500, 500]}),
            self.config.get("inverse", False),
            self.debug
        )

        self.blinky.enable("default")

        return True

    async def step(self):

        await self.blinky.flash()

    def enable(self, name):

        self.blinky.enable(name)

    def disable(self, name):

        self.blinky.disable(name)

    async def sleep(self):

        await self.blinky.wait()
