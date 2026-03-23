

from machine import reset
import uasyncio as asyncio

async def wifi_step(bus, wifi, parameter_buffer):
    if wifi.is_connected() and wifi.wlan_ap.active():
        wifi.wlan_ap.active(False)
        await asyncio.sleep(5)
        reset()

    parameter_buffer.set('IP-address', wifi.get_address()[0])

    if wifi.is_connected():
        await bus.publish("wifi", {"connected": True})
    else:
        await bus.publish("wifi_connected", {"connected": False})

async def wifi_service(bus, profiler, parameter_buffer, wifi):

    wifi.connect()

    while True:

        await profiler.profile("wifi", wifi_step, bus, wifi, parameter_buffer)

        await asyncio.sleep(1)