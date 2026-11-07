import uasyncio as asyncio


class Blinky:
    """
    Асинхронный драйвер светодиодной индикации.

    Формат режима:

        [priority, led_on_ms, led_off_ms]

    Меньшее значение priority = выше приоритет.
    """

    def __init__(self, led, list_blinky, inverse=False, debug=False):

        self._led = led
        self.inverse = inverse
        self._debug = debug

        self._list_blinky = self._precondition(list_blinky)

        self._current_flash = None
        self._current_wait = None
        self.toggle = 1

        # Событие смены режима
        self._changed = asyncio.Event()

    def _precondition(self, list_blinky):

        for k in list_blinky:

            if (
                isinstance(list_blinky[k], list)
                and len(list_blinky[k]) == 3
            ):
                list_blinky[k].append(False)
            else:
                raise ValueError(
                    "Invalid blinky config"
                )

        return list_blinky

    def enable(self, name):

        if (
            name in self._list_blinky
            and not self._list_blinky[name][3]
        ):
            self._list_blinky[name][3] = True

            self._current_flash = (
                self._get_active_mode()
            )

            self._changed.set()

    def disable(self, name):

        if (
            name in self._list_blinky
            and self._list_blinky[name][3]
        ):
            self._list_blinky[name][3] = False

            self._current_flash = (
                self._get_active_mode()
            )

            self._changed.set()

    def is_active(self, name):

        if name in self._list_blinky:
            return self._list_blinky[name][3]

        return None

    async def wait(self):
        """
        Ожидание с возможностью
        немедленного прерывания
        при смене режима.
        """

        self._changed.clear()

        try:

            await asyncio.wait_for_ms(
                self._changed.wait(),
                self._current_wait
            )

            return False

        except asyncio.TimeoutError:

            return True

    async def flash(self):

        cfg = self._current_flash

        if not cfg:
            self._led_off()
            return False

        if not cfg[3]:
            self._led_off()
            return False

        self._led_toggle()

        self._current_wait = cfg[self.toggle]

        return True

    def _led_toggle(self):

        # OFF
        if self.toggle == 1:
            self._led_off()
            self.toggle = 2

        # ON
        else:
            self._led_on()
            self.toggle = 1

    def _led_off(self):
        if self.inverse:
            self._led.on()
        else:
            self._led.off()

    def _led_on(self):
        if self.inverse:
            self._led.off()
        else:
            self._led.on()

    def _get_active_mode(self):

        best_key = None
        best_prio = 999

        for k, v in self._list_blinky.items():

            prio = v[0]
            active = v[3]

            if active and prio < best_prio:

                best_prio = prio
                best_key = k

        if best_key:
            return self._list_blinky[best_key]

        return None