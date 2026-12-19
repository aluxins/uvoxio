import asyncio

from machine import Pin
from time import ticks_ms, ticks_diff

from uvoxio.core.service import Service


class ButtonService(Service):
    """
    Universal physical button service.

    Generates the EVT_BUTTON event when the button is released.

    event.data:
        duration_ms — button press duration in milliseconds.
    """

    SLEEP = 0

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.pin = None
        self._irq_flag = None

        self._pressed = False
        self._pressed_at = 0

        self._debounce_ms = 50
        self._active_level = 0

    async def initialize(self):

        pin_number = self.config.get("gpio_pin", 9)

        self._active_level = self.config.get(
            "active_level", 0
        )

        self._debounce_ms = self.config.get(
            "debounce_ms", 50
        )

        pull = self.config.get("pull", "up")

        if pull == "up":
            pull_mode = Pin.PULL_UP
        elif pull == "down":
            pull_mode = Pin.PULL_DOWN
        else:
            pull_mode = None

        self._irq_flag = asyncio.ThreadSafeFlag()

        self.pin = Pin(
            pin_number,
            Pin.IN,
            pull=pull_mode
        )

        # IRQ is used only to wake up asyncio.
        self.pin.irq(
            handler=self._irq_handler,
            trigger=Pin.IRQ_FALLING | Pin.IRQ_RISING
        )

        if self.debug:
            print("ButtonService initialized:", pin_number)

        return True

    def _irq_handler(self, pin):
        """
        Interrupt context.

        Do not use print, create objects, interact with EventBus,
        or start asyncio tasks.
        """
        self._irq_flag.set()

    async def step(self):

        # Wait for a GPIO state change.
        await self._irq_flag.wait()

        # Wait for contact bounce to settle.
        await asyncio.sleep_ms(self._debounce_ms)

        level = self.pin.value()

        if level == self._active_level:

            # Button pressed.
            if not self._pressed:
                self._pressed = True
                self._pressed_at = ticks_ms()

                if self.debug:
                    print("Button pressed")

        else:

            # Button released.
            if self._pressed:

                duration = ticks_diff(
                    ticks_ms(),
                    self._pressed_at
                )

                self._pressed = False

                self._emit(duration)

    def _emit(self, duration):

        event_id = getattr(
            self.bus,
            "EVT_BUTTON",
            None
        )

        if event_id is None:
            if self.debug:
                print("ButtonService: EVT_BUTTON not defined")
            return

        if not self.bus.push(event_id, duration):
            if self.debug:
                print("ButtonService: event queue full")
            return

        if self.debug:
            print("Button released:", duration, "ms")

    async def shutdown(self):

        if self.pin is not None:
            self.pin.irq(handler=None)
            self.pin = None

        self._irq_flag = None

        self._pressed = False

        if self.debug:
            print("ButtonService stopped")
