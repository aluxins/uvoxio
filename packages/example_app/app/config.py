from uvoxio.core.helpers import device_id, deep_update
from uvoxio.config import CONFIG

deep_update(
    CONFIG,
    {

        "Debug": True,

        # ---------------------------------------------------
        # Профили запуска Supervisor.
        # Сервисы, отсутствующие в списке, не импортируются и не создаются.
        # ---------------------------------------------------

        "System": {
            "profile_key": "SYSTEM_PROFILE",
            "default_profile": "configuration",
            "profiles": {
                "configuration": {
                    "services": (
                        "WiFiService",
                        "WebService",
                        "MQTTService",
                        "BlinkyService",
                        "NtpService",
                        "ButtonService",
                        "APPService",
                    ),
                    "service_config": {
                        "WiFiService": {
                            "ap_mode": 1,  # AP_MODE_ALWAYS
                            "enable_timeout_control": True,
                        }
                    },
                },

                "normal": {
                    "services": (
                        "WiFiService",
                        "ZigbeeService",
                        "MQTTService",
                        "BlinkyService",
                        "NtpService",
                        "ButtonService",
                        "APPService",
                    ),
                    "service_config": {
                        "WiFiService": {
                            "ap_mode": 3,  # AP_MODE_DISABLED
                            "enable_timeout_control": True,
                        }
                    },
                },

                "maintenance": {
                    "services": (
                        "WiFiService",
                        "WebService",
                        "MQTTService",
                        "BlinkyService",
                        "NtpService",
                        "ButtonService",
                        "APPService",
                    ),
                    "service_config": {
                        "WiFiService": {
                            "ap_mode": 2,  # AP_MODE_STARTUP
                            "enable_timeout_control": True,
                        }
                    },
                },
            },
        },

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
            "button_switch_ms": 3000,
            "button_configuration_ms": 10000,
        },

        "ZigbeeService": {
            "permit_join_startup": True,
            "permit_join_duration_s": 255,
            "permit_join_auto_discover": True,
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
                [b"Uvoxio_" + device_id().encode() + b"/configure", 1],
                [b"Uvoxio_" + device_id().encode() + b"/ping", 0]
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

        "ButtonService": {
            "gpio_pin": 22,
            "active_level": 0,
            "pull": "up",
            "debounce_ms": 50,
        },

        "NtpService": {

        },

        # ---------------------------------------------------
        # События шины сообщений.
        # ---------------------------------------------------

        "bus": {
            "EVT_SECURITY_PASSWORD": 12,
            "EVT_SET_SETTINGS": 13,
        }

    }
)
