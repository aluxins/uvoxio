import uasyncio as asyncio
from time import time
from core.queue import Queue

async def app_step(bus, queue, blinky, parameter_buffer):
    event, data = await queue.get()

    if event == 'reader_update' and data["card"]:
        parameter_buffer.set("card", data["card"])
        parameter_buffer.set("card_time", time())
        blinky.enable("1_card_reader")

    if event == 'radar_update' and data["distance"]:
        parameter_buffer.set("distance", data["distance"])

    if event == 'radar_info':
        if data["radar_version"]:
            parameter_buffer.set("Radar version", data["radar_version"])

        if data["radar_serial"]:
            parameter_buffer.set("Radar serial", data["radar_serial"])

        if data["radar_distance"]:
            parameter_buffer.set("Radar distance", data["radar_distance"])

    if event == 'wifi':
        if data["connected"]:
            blinky.enable("2_wifi_connect")
            blinky.disable("3_wifi_at_mode")
        else:
            blinky.enable("3_wifi_at_mode")
            blinky.disable("2_wifi_connect")

    # Для сброса прочитанной карты.
    if time() - parameter_buffer.get("card_time", 0) >= 2:
        parameter_buffer.set("card", None)
        blinky.disable("1_card_reader")


async def device_app(bus, profiler, blinky, parameter_buffer):
    queue = Queue()

    bus.subscribe("wifi", queue)
    bus.subscribe("radar_info", queue)
    bus.subscribe("radar_update", queue)
    bus.subscribe("reader_update", queue)

    while True:

        await profiler.profile("app", app_step, bus, queue, blinky, parameter_buffer)

        await asyncio.sleep_ms(0)
