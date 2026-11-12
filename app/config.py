from core.helpers import device_id, hash_sha256
from random import randrange

from lib.basic_auth import BasicAuth

CONFIG = {

    "SecureConfig": {
        "prefix": "cfg",
        "path": "flash/config",
        "salt": b'K7S$ha9Ne',  # product salt

    # ---------------------------------------------------
    # settings. Изменяемые и хранимые настройки на flash.
    # ---------------------------------------------------

        "settings": {
            "AP_SSID": "Guardix_" + str(randrange(999)) + device_id()[-4:],
            "AP_PASSWORD": "12345678",
            "STA_SSID": "",
            "STA_PASSWORD": "",
            "WEB_SERVER_USERNAME": "admin",
            "WEB_SERVER_PASSWORD": hash_sha256("password"),
            "KEYS": []
        },
    },

    # ---------------------------------------------------
    # config. Неизменяемые настройки сервисов.
    # ---------------------------------------------------

    "APPService": {
        "version": "1.0.1",
        "check": 60, # Проверка инициализации при запуске
        "sse_status": 10, # Интервал в секундах между отправкой sse сообщения status.
        "sse_profiler": 180 # Интервал в секундах между отправкой sse сообщения profiler.
    },

    "HTTPService": {
        "web_server": {
            "host": '0.0.0.0',
            "port": 80,
            "auth": BasicAuth
        },
    },

    "MQTTService": {
        "client_id": "guardix24g_" + device_id(),
        "host": "192.168.0.15",
        "port": 1883,
        "user": "user",
        "password": "password",
        "socket_timeout": 2,
        # "message_timeout": 120,
        # "keepalive": 45,
        # "queue_file": "queue_mqtt.json",
        "queue_normal_limit": 20,
        "queue_priority_limit": 10,
        "normal_spill_batch": 10,
        "subs": [
            # [topic, qos]
            [b"device/sensor/cmd", 0],
            [b"device/distance", 1]
        ]
    },

    "BlinkyService": {
        "list": {
            "alarm_toggle": [0, 100, 100],
            "card_not_found": [0, 1000, 1000],
            "card_reader": [1, 1000, False],
            "wifi_connect": [2, 300, 5000],
            "wifi_at_mode": [3, 1000, 500],
            "default": [4, 5000, False]
        },

        "inverse": False
    },

    "RadarService": {
        "size_buff": 10,
        "agc": False,
    }

}
