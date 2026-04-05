import uasyncio as asyncio
from time import time
from machine import freq, reset
from sys import platform

# Проверка инициализации при запуске.
async def init_check(parameter_buffer, debug):
    if debug: print('Init check: start.')
    await asyncio.sleep(60)
    for k in ['Radar distance', 'distance']:
        if not parameter_buffer.get(k):
            reset()
    if debug: print('Init check: OK.')

async def app_step(bus, event, blinky, parameter_buffer, set_distance_handler):

    # Для сброса прочитанной карты.
    if time() - parameter_buffer.get("card_time", 0) >= 2:
        parameter_buffer.set("card", None)
        blinky.disable("card_reader")

    # Обработка событий.
    if bus.pop(event):

        evt = event[0]
        val = event[1]

        if evt == bus.EVT_CARD_IN:
            print("CARD:", val)
            blinky.enable("card_reader")
            parameter_buffer.set("card", val)
            parameter_buffer.set("card_time", time())

        if evt == bus.EVT_WIFI_CONNECT:
            if val:
                blinky.enable("wifi_connect")
                blinky.disable("wifi_at_mode")
            else:
                blinky.enable("wifi_at_mode")
                blinky.disable("wifi_connect")

            parameter_buffer.set("WiFi connected", val)
            print("WIFI CONNECTED", val)

        if evt == bus.EVT_IP:
            parameter_buffer.set('IP-address', val)
            print("IP", val)

        if evt == bus.EVT_RUNTIME_DISTANCE:
            parameter_buffer.set('distance', val)

        if evt == bus.EVT_SET_RADAR_DISTANCE:
            parameter_buffer.set('Radar distance', await set_distance_handler(val))

        if evt == bus.EVT_RADAR_VERSION:
            parameter_buffer.set('Radar version', val)
        if evt == bus.EVT_RADAR_SERIAL:
            parameter_buffer.set('Radar serial', val)
        if evt == bus.EVT_RADAR_DISTANCE:
            parameter_buffer.set('Radar distance', val)

        if evt == bus.EVT_PROFILER_REPORT:
            parameter_buffer.set("Profiler report", val)

def parameter_init(parameter_buffer, version):
    parameter_buffer.set('IP-address', "")
    parameter_buffer.set('Version', version)
    parameter_buffer.set('Platform', platform)
    parameter_buffer.set("Chip Frequency", f"{freq() // 1_000_000}MHz")
    parameter_buffer.set("WiFi connected", False)
    parameter_buffer.set("Radar version", "")
    parameter_buffer.set("Radar serial", "")
    parameter_buffer.set("Radar distance", 0)
    parameter_buffer.set("distance", 0)
    parameter_buffer.set("card", None)
    parameter_buffer.set("card_time", 0)
    parameter_buffer.set("Profiler report", None)

async def device_app(bus, profiler, blinky, parameter_buffer, set_distance_handler, version, debug):

    parameter_init(parameter_buffer, version)

    check = asyncio.create_task(init_check(parameter_buffer, debug))

    event = [0, None]
    while True:
        await profiler.profile("app", app_step, bus, event, blinky, parameter_buffer, set_distance_handler)

        await asyncio.sleep_ms(0)
