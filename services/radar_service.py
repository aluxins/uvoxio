import uasyncio as asyncio

# Инициализация радара LD2402.
async def radar_init(radar, bus):
    print('Radar init.')
    radar.set_stream_status(False)
    await asyncio.sleep_ms(500)
    await radar.enter_config()
    bus.push(bus.EVT_RADAR_VERSION, await radar.get_version())
    bus.push(bus.EVT_RADAR_SERIAL, await radar.get_serial())
    bus.push(bus.EVT_RADAR_DISTANCE, await radar.read_param(radar.PARAM_MAX_DISTANCE))
    await radar.set_output_mode("normal")
    await radar.save_params()
    #if version_compare(parameter_buffer.get('Sensor-version')[1:], '3.3.4'):
    #    await radar.set_agc() # Режим АРУ
    await radar.exit_config()
    await asyncio.sleep_ms(500)

async def radar_step(bus, radar):

    data = await radar.read()

    if data and data["distance"]:
        bus.push(bus.EVT_RUNTIME_DISTANCE, data["distance"])

async def radar_service(bus, profiler, radar):
    print("Starting radar service.")

    await radar_init(radar, bus)

    radar.set_stream_status(True)

    while True:

        await profiler.profile("radar", radar_step, bus, radar)

        await asyncio.sleep_ms(0)
