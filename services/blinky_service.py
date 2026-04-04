import uasyncio as asyncio

async def blinky_step(blinky):
    await blinky.flash()

async def blinky_service(bus, profiler, blinky):
    print("Starting blinky service.")

    blinky.enable("default")

    while True:

        await profiler.profile("blinky", blinky_step, blinky)

        await asyncio.sleep_ms(0)