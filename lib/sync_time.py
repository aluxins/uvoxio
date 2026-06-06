import time
import ntptime
from machine import Timer


class SyncTime:
    """
    Синхронизация времени.

    Example:
        sync_time = SyncTime(host=pool.ntp.org, ntp_delta=3155673600, debug=True)
        sync_time.set_update()

        print("Current time in the time zone for UTC + 3 hours:", SyncTime.local_time(3 * 3600))
    """

    def __init__(self, host=None, ntp_delta=None, debug=False):
        # Set a custom NTP server
        if host is not None:
            ntptime.host = host
            ntptime.NTP_DELTA = ntp_delta if ntp_delta else 3155673600

        self.status = False
        self.debug = debug

    def run_sync(self):
        """
        Синхронизация времени.
        """
        try:
            ntptime.settime()
            self.status = True
            if self.debug: print('Time has been synchronized')
        except Exception as e:
            if self.debug: print(f'Error synchronizing time: {e}')

    def set_update(self, period=3600000):
        """
        Set up a timer to synchronize time every hour.
        period - ms.
        """
        try:
            timer = Timer(1)
            timer.init(period=period, mode=Timer.PERIODIC, callback=lambda t: self.run_sync())
            if self.debug: print('The time synchronization timer is set.')
        except Exception as e:
            if self.debug: print(f'Timer synchronization set error: {e}')

    @staticmethod
    def local_time(time_zone_offset=0):
        """
        Time zone offset in seconds (e.g., for UTC + 3 hours).
        """

        # Get the current UTC time
        utc_time = time.time()

        # Calculate the local time
        local_time = utc_time + time_zone_offset

        # Convert to local time tuple
        local_time_tuple = time.localtime(local_time)

        return local_time_tuple
