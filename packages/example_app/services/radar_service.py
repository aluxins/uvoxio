import uasyncio as asyncio

from uvoxio.core.helpers import version_compare, percentage_difference
from uvoxio.core.service import Service


class RadarService(Service):

    SLEEP = 10

    # Интервал времени в ms, через который будет произведена повторная
    # инициализация радара в случае неуспешной предыдущей попытки.
    REINIT = 1000

    def __init__(self, radar, **kwargs):

        super().__init__(**kwargs)

        self.radar = radar
        self.size_buff = self.config.get("size_buff") # Размер буфера значений дистанции для получения среднего значения.
        self.agc = self.config.get("agc") # Automatic gain control.

        self.failed = 0

        # Буфер содержит указатель (последний индекс) и текущее значение дистанции (предпоследний индекс).
        self.distance_buff = [0 for _ in range(self.size_buff + 2)]

    async def initialize(self):

        if self.debug: print('Starting radar service.')

        await self.radar.init_params(
            agc=self.agc and version_compare(self.radar.version[1:], '3.3.4')
        )

        if self.radar.version:
            self.bus.push(self.bus.EVT_RADAR_VERSION, self.radar.version)

        if self.radar.serial:
            self.bus.push(self.bus.EVT_RADAR_SERIAL, self.radar.serial)

        if self.radar.distance:
            self.bus.push(self.bus.EVT_RADAR_DISTANCE, self.radar.distance)

            await asyncio.sleep_ms(500)
            self.radar.set_stream_status(True)

    async def step(self):

        # Повторная инициализация радара в случае провала первичной.
        if not self.radar.distance:

            if self.failed >= self.REINIT:

                self.failed = 0
                await self.initialize()

            self.failed += self.SLEEP

            return

        # Получение и обработка данных от радара.
        data = await self.radar.read()

        if data and data["distance"]:

            length = len(self.distance_buff)
            key = length - 1
            current = length - 2

            self.distance_buff[self.distance_buff[key]] = int(data["distance"])
            self.distance_buff[key] += 1

            # Усреднение накопленных значений.
            if self.distance_buff[key] >= length - 2:

                summ = 0

                k = 0
                for v in self.distance_buff:

                    summ += v
                    k += 1

                    if k >= length - 2:
                        break

                self.distance_buff[key] = 0
                distance_avg = int(summ / (length - 2))

                if percentage_difference(distance_avg, self.distance_buff[current]) > 5:
                    self.distance_buff[current] = distance_avg
                    self.bus.push(self.bus.EVT_RUNTIME_DISTANCE, distance_avg)

    async def set_distance(self, distance):

        try:
            return await self.radar.set_distance(distance)
        except Exception as e:
            if self.debug: print(f'Error setting distance: {e}')

        return False