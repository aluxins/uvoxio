from random import randrange

from uvoxio.core.helpers import device_id, hash_sha256
from uvoxio.lib.basic_auth import BasicAuth

CONFIG = {

    "Debug": True,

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
            "KEYS": [],

            "mqtt_server": "192.168.0.1",
            "mqtt_port": 1883,
            "mqtt_username": "",
            "mqtt_password": "",
            "mqtt_keepalive": 120,
        },
    },

    # ---------------------------------------------------
    # config. Неизменяемые настройки сервисов.
    # ---------------------------------------------------

    "APPService": {
        "version": "1.0.1",
        "check": 60, # Проверка инициализации при запуске
    },

    "ZigbeeService": {

    },

    "WebService": {
        "web_server": {
            "host": '0.0.0.0',
            "port": 80,
            "auth": BasicAuth,
            "sse": {
                "status_interval": 10,  # Интервал в секундах между отправкой sse сообщения status.
                "profiler_interval": 180,  # Интервал в секундах между отправкой sse сообщения profiler.
            }
        },

        "path_html": "/rom",
        "path_html_fallback": "/lib/example_app/web/html",
    },

    "MQTTService": {
        "client_id": "guardix24g_" + device_id(),
        "socket_timeout": 2,
        "message_timeout": 10,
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
            "alarm_toggle":     [0, 100, 100],
            "card_not_found":   [1, 1000, 1000],
            "card_reader":      [2, 1000, False],
            "mqtt_issue":       [3, 300, 300],
            "wifi_connect":     [4, 300, 5000],
            "wifi_at_mode":     [5, 1000, 1000],
            "default":          [6, 3000, 3000]
        },

        "gpio_pin": 23,
        "inverse": False
    },

    "RadarService": {
        "size_buff": 10,
        "agc": False,
        "uart_tx": 4,
        "uart_rx": 5
    },

    "ReaderService": {
        "spi": {
            "id": 1,
            "baudrate": 2_000_000,
            "polarity": 0,
            "phase": 0,
            "sck": 6,
            "mosi": 7,
            "miso": 2,
            "cs": 0}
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
        "EVT_PROFILER_REPORT":      0,
        "EVT_CARD_IN":              1,
        "EVT_CARD_OUT":             2,
        "EVT_WIFI_CONNECT":         3,
        "EVT_IP":                   4,
        "EVT_RUNTIME_DISTANCE":     5,
        "EVT_RADAR_VERSION":        6,
        "EVT_RADAR_SERIAL":         7,
        "EVT_RADAR_DISTANCE":       8,
        "EVT_SET_RADAR_DISTANCE":   9,
        "EVT_MQTT_CONNECTED":       10,
        "EVT_MQTT_DISCONNECTED":    11,
        "EVT_MQTT_IN":              12,
        "EVT_MQTT_PING":            13,
        "EVT_MQTT_PUBLISH":         14,
        "EVT_MQTT_PUBLISH_PID":     15,
        "EVT_MQTT_PUBLISH_STATUS":  16,
        "EVT_SECURITY_PASSWORD":    17,
        "EVT_WIFI_RSSI":            18,
        "EVT_SET_SETTINGS":         19,
    }

}
