import uasyncio as asyncio

async def mqtt_step(mqtt, i):

    if i[1] >= 5:

        # return: None od PID for QoS==1 (only if the message is sent immediately, otherwise it returns None)
        status = await mqtt.publish(
            "device/card",
            {
                "uid": "A1B" + str(i[0])
            },
            # When we have messages with the retain flag set, only one last message with that flag is sent!
            # Когда у нас есть сообщения с установленным флагом сохранения, отправляется только одно последнее
            # сообщение с этим флагом!
            retain=False,

            qos=1
        )
        print("MQTT:", i[0], "Status:", status)
        print("queue: ", len(mqtt.queue))
        i[0] += 1
        i[1] = 0

    i[1] += 1

    # The below functions should be run as often as possible.
    # There may be a problem with the connection. (MQTTException(7,), 9)
    # In the following way, we clear the queue.
    for _ in range(500):
        mqtt.client.check_msg()  # needed when publish(qos=1), ping(), subscribe()
        mqtt.client.send_queue()  # needed when using the caching capabilities for unsent messages
        if not mqtt.client.things_to_do():
            break
        await asyncio.sleep_ms(1)


    if mqtt.client.is_conn_issue():
        print("MQTT reconnect.")
        mqtt.client.reconnect()
    print("MQTT stat:", len(mqtt.client.msg_to_send), len(mqtt.client.sub_to_send),
          len(mqtt.client.msg_to_confirm), len(mqtt.client.sub_to_confirm))
    await asyncio.sleep_ms(2000)

async def mqtt_service(bus, profiler, mqtt):
    print("Starting mqtt service.")
    await mqtt.start()

    i = [0, 0]
    while True:

        await profiler.profile("mqtt", mqtt_step, mqtt, i)

        await asyncio.sleep_ms(0)
