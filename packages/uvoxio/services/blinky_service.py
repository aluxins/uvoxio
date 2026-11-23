from uvoxio.core.service import Service
from uvoxio.lib.blinky import Blinky


class BlinkyService(Service):

    def __init__(self, led_pin, **kwargs):

        super().__init__(**kwargs)
        self.led_pin = led_pin
        self.blinky = Blinky(
            self.led_pin,
            self.config.get("list", {"default": [0, 500, 500]}),
            self.config.get("inverse", False),
            self.debug
        )

    async def initialize(self):

        if self.debug: print("Starting blinky service.")

        self.blinky.enable("default")

    async def step(self):

        await self.blinky.flash()

    def enable(self, name):

        self.blinky.enable(name)

    def disable(self, name):

        self.blinky.disable(name)

    async def sleep(self):

        await self.blinky.wait()
