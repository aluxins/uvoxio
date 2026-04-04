import uasyncio as asyncio

async def reader_step(reader, bus):
    card = await reader.read(string_uid=True)
    if card:
        bus.push(bus.EVT_CARD_IN, card)

async def reader_service(bus, profiler, reader):
    print("Starting reader service.")
    await reader.start()

    while True:

        await profiler.profile("reader", reader_step, reader, bus)

        await asyncio.sleep_ms(0)