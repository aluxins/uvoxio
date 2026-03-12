import asyncio

'''
Мигание индикатором.

На входе список вариантов миганий индикатора. Если запущено сразу несколько вариантов, то индикатор
исполняет вариант, который находится выше в списке (становится приоритетным).

Использование:
    list_blinky = {
        "cycle_1" : [0.1, 0.1],
        "cycle_2" : [0.5, 5],
        "cycle_3" : [5, 0.5],
        ...
        "default": [1, 1]
    }
    
    led = Pin(8, Pin.OUT)
    
    blinky = Blinky(led, list_blinky)
    
    blinky.start("cycle_1")
    blinky.stop("cycle_1")
    
'''
class Blinky:
    def __init__(self, led, list_blinky=None, debug=False):
        self._led = led
        self._list_blinky = self.__precondition(list_blinky)
        self._debug = debug

    def __precondition(self, list_blinky):
        for k in list_blinky:
            if type(list_blinky[k]) is list and len(list_blinky[k]) == 2:
                list_blinky[k].append(False)
            else:
                if self._debug: print("The structure list blinky is not valid.")
                list_blinky = None
                break
        return list_blinky

    def start(self, name):
        if name in self._list_blinky:
            self._list_blinky[name][2] = True

    def stop(self, name):
        if name in self._list_blinky:
            self._list_blinky[name][2] = False

    def is_active(self, name):
        if name in self._list_blinky:
            return self._list_blinky[name][2]
        return None

    async def _process(self):
        self._led.on()

        while True:

            for k in self._list_blinky:
                if self._list_blinky[k][2]:
                    self._led.off()
                    await asyncio.sleep(self._list_blinky[k][0])
                    self._led.on()
                    await asyncio.sleep(self._list_blinky[k][1])
                    break

            await asyncio.sleep(0)

    def run(self):
        asyncio.create_task(self._process())