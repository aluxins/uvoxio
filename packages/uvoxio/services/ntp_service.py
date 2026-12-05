import asyncio
import time
import ntptime

from uvoxio.core.service import Service


class NtpService(Service):

    DEPENDS = (
        "WiFiService",
    )

    SLEEP = 10_000

    def __init__(self, **kwargs):

        super().__init__(**kwargs)

        self._interval = self.config.get("interval", 3600 * 6)
        self._interval_error = 3600
        self._sleep = 0

        if self._interval < 3600:
            raise ValueError("The interval should be more than 1 hour.")

        # Set a custom NTP server
        host = self.config.get("host", None)
        if host is not None:
            ntptime.host = host
            ntptime.NTP_DELTA = self.config.get("ntp_delta", 3155673600)

        # Pausing is necessary to wait for a Wi‑Fi connection to become available.
        # The application must call resume() after connecting to the network.
        self.pause()

    async def initialize(self):

        return True

    async def step(self):

        try:
            ntptime.settime()
            self._sleep = self._interval
            if self.debug:
                print("NTP synchronized:", time.localtime())

        except Exception as e:
            self._sleep = self._interval_error
            if self.debug: print("NTP error: %s", e)

    async def sleep(self):

        await asyncio.sleep(self._sleep)