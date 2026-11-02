from core.service import Service
from lib.blinky import Blinky


class BlinkyService(Service):

    NAME = "blinky"

    def __init__(self, led_pin_board, list_blinky):

        super().__init__()
        self.led_pin_board = led_pin_board
        self.list_blinky = list_blinky

        self.blinky = Blinky(led_pin_board, list_blinky, self.debug)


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
