from uvoxio.core.helpers import device_id, deep_update
from uvoxio.config import CONFIG

deep_update(
    CONFIG,
    {

        "Debug": True,

        "SecureConfig": {
            "salt": b'Secret',  # product salt

            # ---------------------------------------------------
            # settings. Изменяемые и хранимые настройки на flash.
            # ---------------------------------------------------

            "settings": {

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
                "sse": {
                    "status_interval": 10,  # Интервал в секундах между отправкой sse сообщения status.
                    "profiler_interval": 180,  # Интервал в секундах между отправкой sse сообщения profiler.
                }
            },

            "path_html": "/rom",
            "path_html_fallback": "/lib/example_app/web/html",
        },

        "MQTTService": {
            "subs": [
                [b"Uvoxio_" + device_id().encode() + b"/test/cmd", 0],
                [b"Uvoxio_" + device_id().encode() + b"/ping", 1]
            ]
        },

        "BlinkyService": {
            "list": {
                "mqtt_issue": [1, 300, 300],
                "wifi_connect": [2, 300, 5000],
                "wifi_at_mode": [3, 1000, 1000],
                "default": [4, 3000, 3000]
            },

            "gpio_pin": 23,
            "inverse": False
        },

        "NtpService": {

        },

        # ---------------------------------------------------
        # События шины сообщений.
        # ---------------------------------------------------

        "bus": {
            "EVT_SECURITY_PASSWORD": 10,
            "EVT_SET_SETTINGS": 11,
        }

    }
)
