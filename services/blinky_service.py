async def blinky_step(blinky):
    await blinky.flash()

async def blinky_service(bus, profiler, blinky):
    print("Starting blinky service.")

    blinky.enable("9_default")

    while True:

        await profiler.profile("blinky", blinky_step, blinky)