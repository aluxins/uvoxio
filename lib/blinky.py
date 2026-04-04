import asyncio

'''
Мигание индикатором.

На входе список вариантов миганий индикатора. Если запущено сразу несколько вариантов, то индикатор
исполняет вариант, который находится выше в списке (становится приоритетным).

Использование:
    list_blinky = {
        "cycle_1" : [1, 0.1, 0.1],
        "cycle_2" : [2, 0.5, 5.0],
        "cycle_3" : [3, 5.0, 0.5],
        ...
        "default":  [99, 1.0, 1.0]
    }
    
    led = Pin(8, Pin.OUT)
    
    blinky = Blinky(led, list_blinky)
    
    blinky.enable("cycle_1")
    blinky.disable("cycle_1")
    
'''


class Blinky:
    def __init__(self, led, list_blinky=None, debug=False):
        self._led = led
        self._list_blinky = self.__precondition(list_blinky)
        self._debug = debug
        self._delay_brake = False
        self._current_flash = ['', 0, 0, False]

    def __precondition(self, list_blinky):
        for k in list_blinky:
            if type(list_blinky[k]) is list and len(list_blinky[k]) == 3:
                list_blinky[k].append(False)
            else:
                if self._debug: print("The structure list blinky is not valid.")
                return False

        return list_blinky

    def enable(self, name):
        if name in self._list_blinky and not self._list_blinky[name][3]:
            self._list_blinky[name][3] = True
            self._delay_brake = True
            self._current_flash = self._get_active_mode()

    def disable(self, name):
        if name in self._list_blinky and self._list_blinky[name][3]:
            self._list_blinky[name][3] = False
            self._delay_brake = True
            self._current_flash = self._get_active_mode()

    def is_active(self, name):
        if name in self._list_blinky:
            return self._list_blinky[name][3]
        return None

    async def flash(self):
        self._led.on()

        cfg = self._current_flash
        if cfg[3]:
            self._led.off()
            await self._delay(cfg[1])
            self._led.on()
            await self._delay(cfg[2])
            self._delay_brake = False

    async def _delay(self, s):
        i = 0
        while i <= s:
            i += 0.1
            if self._delay_brake:
                break

            await asyncio.sleep_ms(100)

    def _get_active_mode(self):
        best_key = None
        best_prio = 999

        for k, v in self._list_blinky.items():
            prio = v[0]
            active = v[3]

            if prio < best_prio and active:
                best_prio = prio
                best_key = k

        return self._list_blinky[best_key] if best_key else None