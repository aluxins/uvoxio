from random import randrange

from uvoxio.core.helpers import device_id, hash_sha256

CONFIG = {

    "Debug": False,

    "SecureConfig": {
        "prefix": "cfg",
        "path": "flash/config",
        "salt": b'SALT',  # product salt

    # ---------------------------------------------------
    # settings. Изменяемые и хранимые настройки на flash.
    # ---------------------------------------------------

        "settings": {
            "AP_SSID": "Uvoxio_" + str(randrange(999)) + device_id()[-4:],
            "AP_PASSWORD": "12345678",
            "STA_SSID": "",
            "STA_PASSWORD": "",
            "WEB_SERVER_USERNAME": "admin",
            "WEB_SERVER_PASSWORD": hash_sha256("password"),
            "mqtt_server": "192.168.0.1",
            "mqtt_port": 1883,
            "mqtt_username": "",
            "mqtt_password": "",
            "mqtt_keepalive": 120,
            "SYSTEM_PROFILE": "configuration",
        },
    },

    # ---------------------------------------------------
    # config. Неизменяемые настройки сервисов.
    # ---------------------------------------------------

    "ZigbeeService": {

    },

    "WebService": {
        "web_server": {
            "host": '0.0.0.0',
            "port": 80,
        },

        "path_html": "/rom",
        "path_html_fallback": "",
    },

    "MQTTService": {
        "client_id": "Uvoxio_" + device_id(),
        "subs": [] # [topic, qos]
    },

    "BlinkyService": {
        "list": {
            "default": [1, 3000, 3000]
        },

        "gpio_pin": 8,
        "inverse": False
    },

    "NtpService": {
        "host": None,
        "ntp_delta": None,
        "interval": 3600 * 6 # system clock synchronization interval
    },

    # ---------------------------------------------------
    # События шины сообщений.
    # ---------------------------------------------------

    "bus": {
        "EVT_WIFI_CONNECT":         1,
        "EVT_WIFI_RSSI":            2,
        "EVT_IP":                   3,
        "EVT_MQTT_CONNECTED":       4,
        "EVT_MQTT_IN":              5,
        "EVT_MQTT_PUBLISH_PID":     6,
        "EVT_MQTT_PUBLISH_STATUS":  7,
        "EVT_ZIGBEE_DEVICE_ADDED":  8,
        "EVT_ZIGBEE_ATTRIBUTES":    9,
        "EVT_PROFILE_REQUEST":      10,
        "EVT_BUTTON":               11,
    }

}
