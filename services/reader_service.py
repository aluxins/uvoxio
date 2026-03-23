import uasyncio as asyncio

async def reader_step(bus, reader):
    card = await reader.read()
    await bus.publish("reader_update", {"card": card})

    if card:
        await asyncio.sleep_ms(1000)

async def reader_service(bus, profiler, reader):
    print("Starting reader service.")
    await reader.start()

    while True:

        await profiler.profile("reader", reader_step, bus, reader)