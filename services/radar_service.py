import uasyncio as asyncio

# Инициализация радара LD2402.
async def radar_init(radar, info):
    print('Radar init.')
    radar.set_stream_status(False)
    await asyncio.sleep_ms(500)
    await radar.enter_config()
    info["radar_version"] = await radar.get_version()
    info["radar_serial"] = await radar.get_serial()
    info["radar_distance"] = await radar.read_param(radar.PARAM_MAX_DISTANCE)
    await radar.set_output_mode("normal")
    await radar.save_params()
    #if version_compare(parameter_buffer.get('Sensor-version')[1:], '3.3.4'):
    #    await radar.set_agc() # Режим АРУ
    await radar.exit_config()
    await asyncio.sleep_ms(500)
    return info

# Запись дистанции обнаружения в памяти радара LD2402.
async def sensor_distance_set(radar, distance, distance_buff):
    if distance != distance_buff:
        try:
            return await radar.set_distance(distance, stream=True)
        except ValueError as error:
            print(error)
    return distance

async def radar_step(bus, radar, parameter_buffer, distance_buff):
    await sensor_distance_set(radar, parameter_buffer.get('Radar distance'), distance_buff)

    data = await radar.read(50)

    if data:
        await bus.publish("radar_update", data)

async def radar_service(bus, profiler, radar, parameter_buffer):
    print("Starting radar service.")

    info = {"radar_version" : "", "radar_serial" : "", "radar_distance" : ""}
    await bus.publish("radar_info", await radar_init(radar, info))

    distance_buff = parameter_buffer.get('Radar distance')

    radar.set_stream_status(True)

    while True:
        await radar_step(bus, radar, parameter_buffer, distance_buff)

        await profiler.profile("radar", radar_step, bus, radar, parameter_buffer, distance_buff)

        await asyncio.sleep_ms(0)
