from core.helpers import device_id

CONFIG = {

    'MQTTService': {
        "client_id": "guardix24g_" + device_id(),
        "host": "192.168.0.15",
        "port": 1883,
        "user": "user",
        "password": "password",
        "socket_timeout": 2,
        #"message_timeout": 120,
        #"keepalive": 45,
        #"queue_file": "queue_mqtt.json",
        "queue_normal_limit": 20,
        "queue_priority_limit": 10,
        "normal_spill_batch": 10,
        "subs": [
            # [topic, qos]
            [b"device/sensor/cmd", 0],
            [b"device/distance", 1]
        ]
    },

}
