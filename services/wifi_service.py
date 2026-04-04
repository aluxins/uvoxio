from machine import reset
import uasyncio as asyncio

async def wifi_step(bus, wifi):
    if wifi.is_connected() and wifi.wlan_ap.active():
        wifi.wlan_ap.active(False)
        await asyncio.sleep(5)
        reset()

    bus.push(bus.EVT_WIFI_CONNECT, wifi.is_connected())
    bus.push(bus.EVT_IP, wifi.get_address()[0])

async def wifi_service(bus, profiler, wifi):

    wifi.connect()

    while True:

        await profiler.profile("wifi", wifi_step, bus, wifi)

        await asyncio.sleep(10)