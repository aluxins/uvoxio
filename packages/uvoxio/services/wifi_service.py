import socket
from time import ticks_ms, ticks_diff
from uvoxio.core.service import Service
from uvoxio.lib.wifi_manager import WifiManager


class WiFiService(Service):
    """
    Wi-Fi service responsible for maintaining the station connection,
    managing the configuration access point, and monitoring network
    availability.

    The service operates in STA mode and uses WifiManager to establish
    and maintain a connection to a configured wireless network. It can
    also start an access point that provides a configuration portal
    when a station connection is unavailable.

    Main responsibilities:
        - Establishing and maintaining the Wi-Fi STA connection.
        - Managing the configuration AP according to the selected AP mode.
        - Detecting loss of network availability.
        - Recovering the connection using soft and hard reconnection
          attempts, followed by device reboot if recovery fails.
        - Publishing Wi-Fi connection state, RSSI, and IP address
          changes through the event bus.

    Configuration:
        ap_mode (int):
            Controls the configuration access point behavior.

            AP_MODE_ALWAYS:
                Start the configuration AP after AP_START_DELAY when
                the network becomes unavailable. The AP remains active
                until the STA connection and network availability
                are restored.

            AP_MODE_STARTUP:
                Start the configuration AP if the initial STA connection
                cannot be established. The AP is stopped after a
                successful STA connection and network availability
                confirmation. If AP_STARTUP_TIMEOUT is greater than zero,
                the startup AP is stopped when the configured time expires.

            AP_MODE_DISABLED:
                Disable the configuration AP completely.

        enable_timeout_control (bool):
            Enables or disables network availability monitoring.

            When enabled, the service considers the network available
            if it has recently received confirmation from the MQTT
            application or successfully established a TCP connection
            to one of the configured gateway ports.

            When disabled, TCP gateway checks and timeout-based
            availability monitoring are skipped. The service relies
            only on the Wi-Fi STA connection state reported by
            WifiManager. MQTT confirmation callbacks are ignored.

    Network availability monitoring:
        The service does not rely exclusively on the WLAN driver
        connection state. A connected STA interface does not necessarily
        mean that the gateway or the external network is reachable.

        When timeout control is enabled, availability is confirmed by:
            - A recent application-level confirmation, typically received
              after a successful MQTT server response.
            - A successful TCP connection to one of GATEWAY_PORTS.

        TCP checks are performed sequentially, one port per service
        iteration, to limit blocking time in the asynchronous event loop.

        The last successful TCP port is remembered and checked first
        during subsequent availability checks.

        A successful confirmation updates the last activity timestamp.
        If no confirmation is received within WLAN_TIMEOUT, the network
        is considered unavailable.

    Connection recovery:
        When the STA interface is connected but network availability
        cannot be confirmed, the service starts a loss timer.

        After WLAN_RECONNECT expires, the service attempts to restore
        the connection. The recovery strategy depends on the number
        of consecutive failed attempts:

            - Initial attempts use a soft Wi-Fi reconnection.
            - Subsequent attempts use a hard Wi-Fi restart.
            - After FAIL_RESET unsuccessful attempts, the device reboots.
            - Starting from FAIL_BACKOFF attempts, the delay between
              reconnection attempts is increased exponentially, up to
              MAX_RECONNECT.

        A successful recovery resets the failure counter and retry delay.

        When the STA interface is physically disconnected, the service
        also treats the connection as unavailable and follows the
        recovery procedure.

    Configuration AP behavior:
        The configuration AP is not restarted while it is active.
        This preserves an ongoing configuration session and prevents
        unnecessary interruption of the configuration portal.

        In AP_MODE_ALWAYS, the AP is started after AP_START_DELAY
        from the beginning of a detected network outage.

        In AP_MODE_STARTUP, the AP is started only when the initial
        connection attempt fails. Its lifetime is controlled by
        AP_STARTUP_TIMEOUT; a value of zero means no time limit.

    Events:
        The service publishes the following events through the event bus:

            EVT_WIFI_CONNECT:
                Wi-Fi readiness state. When timeout control is enabled,
                this includes network availability confirmation.
                When timeout control is disabled, it reflects the STA
                connection state.

            EVT_WIFI_RSSI:
                Current signal strength in dBm, or False when the
                connection is not considered ready.

            EVT_IP:
                Published when the station IP address changes.

    Notes:
        - Network availability monitoring is optional and can be disabled
          for applications that do not use MQTT or where gateway TCP
          ports are unavailable.
        - Disabling timeout control does not disable STA connection
          monitoring or automatic recovery from an actual Wi-Fi
          disconnection.
        - The service performs at most one TCP connection attempt per
          step() call.
        - STARTUP_HEAVY indicates that service initialization is
          considered resource-intensive.
    """

    SLEEP = 10_000
    STARTUP_HEAVY = True

    WLAN_TIMEOUT = 60_000
    WLAN_RECONNECT = 30_000
    MAX_RECONNECT = 600_000

    # Gateway TCP ports used to check network availability.
    GATEWAY_PORTS = (80, 443, 53)
    PING_TIMEOUT = 300       # ms per port attempt
    FAIL_SOFT = 3
    FAIL_BACKOFF = 10
    FAIL_RESET = 30

    # Configuration access point operating modes.
    AP_MODE_ALWAYS = 1       # Enable AP when STA is unavailable.
    AP_MODE_STARTUP = 2      # Enable AP only if STA is unavailable during startup.
    AP_MODE_DISABLED = 3     # AP is fully disabled.

    AP_START_DELAY = 30_000  # Delay before starting AP in ALWAYS mode.
    AP_STARTUP_TIMEOUT = 600_000  # Startup AP operating time: 10 minutes.
                                  # 0 means no time limit.

    def __init__(self, **kwargs):
        """
        Initialize the Wi-Fi service.

        The constructor initializes the service configuration and
        internal state. The actual Wi-Fi manager creation and initial
        connection attempt are performed later by initialize().

        Configuration parameters:
            ap_mode (int, optional):
                Configuration access point operating mode.

                Supported values:
                    AP_MODE_ALWAYS:
                        Start the configuration AP after a network
                        outage has lasted AP_START_DELAY.

                    AP_MODE_STARTUP:
                        Start the configuration AP if the initial
                        STA connection attempt fails.

                    AP_MODE_DISABLED:
                        Disable the configuration AP.

                Defaults to AP_MODE_STARTUP.

            enable_timeout_control (bool, optional):
                Enable network availability monitoring.

                When True, the service uses external checks to determine
                network availability. If confirmation is not received within
                WLAN_TIMEOUT, the connection is considered unavailable.

                When False, gateway TCP checks and timeout-based
                monitoring are disabled. The service relies only on
                the STA connection state.

                Defaults to True.

        Other keyword arguments:
            **kwargs:
                Additional configuration and initialization arguments
                passed to the parent Service constructor.

        Raises:
            ValueError:
                If ap_mode is not one of the supported AP mode values.

        Notes:
            The constructor does not establish a Wi-Fi connection.
            Initialization and connection management are handled
            asynchronously by initialize() and step().
        """


        super().__init__(**kwargs)

        self.ap_mode = self.config.get("ap_mode", self.AP_MODE_STARTUP)
        self.enable_timeout_control = self.config.get("enable_timeout_control", True)

        if self.ap_mode not in (
            self.AP_MODE_ALWAYS,
            self.AP_MODE_STARTUP,
            self.AP_MODE_DISABLED,
        ):
            raise ValueError("Invalid WiFi AP mode: %s" % self.ap_mode)

        self.client = None
        self.gateway = None
        self.ip = None
        self._last_ping = None
        self._ping_interval = int((self.WLAN_TIMEOUT * 2) / 3)
        self._loss_started = None
        self._fail = 0
        self._reconnect = self.WLAN_RECONNECT
        self._gateway_port = None
        self._port_index = 0
        self._ports_checked = 0
        self._last_state = None
        self._last_rssi = None
        self._client_retry_at = 0
        self._ap_started_at = None

    def sta_settings_handler(self):
        ssid = self.settings.get("STA_SSID")
        if ssid:
            return {ssid: self.settings.get("STA_PASSWORD") or ""}
        return {}

    def _create_client(self):
        if self.client is not None:
            return True

        try:
            self.client = WifiManager(
                self.sta_settings_handler,
                ssid=self.settings.get("AP_SSID"),
                password=self.settings.get("AP_PASSWORD"),
                debug=self.debug
            )
            return True
        except Exception as exc:
            self.client = None
            if self.debug:
                print("WiFi manager creation failed:", exc)
            return False

    async def initialize(self):
        if not self._create_client():
            self._client_retry_at = ticks_ms()
            return True

        try:
            if await self.client.connect():
                self._on_connected()
            elif self.ap_mode == self.AP_MODE_STARTUP:
                self._start_config_ap()
        except Exception as exc:
            if self.debug:
                print("WiFi initialize error:", exc)
            if self.ap_mode == self.AP_MODE_STARTUP:
                self._start_config_ap()

        return True

    def _on_connected(self):
        self.set_gateway()
        #self.set_ip()
        self.ping_update()
        if self.debug:
            print("Connected to WiFi Gateway.")

    def _start_config_ap(self):
        if self.client is None or self.ap_mode == self.AP_MODE_DISABLED:
            return False

        try:
            if self.client.is_connected():
                return False

            if self.client.start_ap():
                self._ap_started_at = ticks_ms()
                if self.debug:
                    print("Starting the configuration portal.")
                return True
        except Exception as exc:
            if self.debug:
                print("Configuration AP start failed:", exc)
        return False

    def _ap_active(self):
        """Check the configuration portal state."""
        if self.client is None:
            return False

        # Check the actual interface state.
        wlan_ap = getattr(self.client, "wlan_ap", None)
        if wlan_ap is not None:
            try:
                return wlan_ap.active()
            except Exception:
                return False

        # Fallback for an alternative WifiManager implementation.
        try:
            return self.client.is_config_mode()
        except AttributeError:
            return self._ap_started_at is not None

    def _stop_config_ap(self):
        if self.client is None:
            return
        try:
            if self._ap_active():
                self.client.stop_ap()
        except Exception as exc:
            if self.debug:
                print("Configuration AP stop failed:", exc)
        self._ap_started_at = None

    async def step(self):
        now = ticks_ms()

        if self.client is None:
            if ticks_diff(now, self._client_retry_at) >= 0:
                self._client_retry_at = now + 10_000
                self._create_client()
            return

        connected = self.client.is_connected()
        gateway_status = await self.ping() if connected else False
        ap_active = self._ap_active()

        if connected and gateway_status is True:
            self.reset_reconnect()
            if ap_active:
                self._stop_config_ap()

        elif ap_active:
            # The portal being active is an expected state. Do not restart STA
            # while AP is active, as this may interrupt the configuration session.
            if (
                self.ap_mode == self.AP_MODE_STARTUP
                and self._ap_started_at is not None
                and 0 < self.AP_STARTUP_TIMEOUT <= ticks_diff(now, self._ap_started_at)
            ):
                self._stop_config_ap()
                self._loss_started = now

        else:
            # False: a complete check cycle found no available port.
            # None: checks of the remaining ports are still in progress.
            if gateway_status is False and self._loss_started is None:
                self._loss_started = now

            if self._loss_started is not None:
                # In ALWAYS mode, start AP after the configured delay.
                if (
                    self.ap_mode == self.AP_MODE_ALWAYS
                    and ticks_diff(now, self._loss_started) >= self.AP_START_DELAY
                ):
                    if self._start_config_ap():
                        ap_active = True

                # Do not restart Wi-Fi while searching for a working port.
                if (
                    not ap_active
                    and gateway_status is False
                    and ticks_diff(now, self._loss_started) >= self._reconnect
                ):
                    if await self.reconnect():
                        self.reset_reconnect()
                        self._on_connected()
                        gateway_status = True
                    else:
                        self._loss_started = ticks_ms()

        self.set_gateway()
        if self.set_ip():
            if self.bus is not None:
                self._send_event(self.bus.EVT_IP, self.ip)

        state = self.ready_sta()
        if state != self._last_state:
            self._send_event(self.bus.EVT_WIFI_CONNECT, state)
            self._last_state = state

        rssi = self.client.status("rssi") if state else False
        if rssi != self._last_rssi:
            if self.bus is not None:
                self._send_event(self.bus.EVT_WIFI_RSSI, rssi)
            self.health.set("wifi_rssi", rssi)
            self._last_rssi = rssi

        if self.debug:
            print(
                "WIFI:",
                "STA =", self.client.is_connected(),
                "AP =", self._ap_active(),
                "STATE =", self.client.state,
                "AP_STARTED =", self._ap_started_at,
                "IP_gateway =", self.gateway,
                "IP_device =", self.ip,
                "| PING:", gateway_status,
                "PORT =", self._gateway_port,
                "LOSS =", self._loss_started,
                "FAIL =", self._fail
            )

    def set_ip(self):
        if self.client is None or not self.client.is_connected():
            self.ip = None
            return False
        address = self.client.get_address()
        current = address[0] if address else ""
        if current and current != self.ip:
            self.ip = current
            return True
        return False

    def set_gateway(self):
        if self.client is None or not self.client.is_connected():
            self.gateway = None
            return False

        address = self.client.get_address()
        current = address[2] if address else ""
        if current and current != self.gateway:
            self.gateway = current
            self._gateway_port = None
            self._port_index = 0
            self._ports_checked = 0
            return True
        return False

    def _send_event(self, event, data):
        if self.bus is not None:
            self.bus.push(event, data)

    async def ping(self):
        """
        Confirm network availability.

        True — MQTT or TCP connectivity was confirmed recently.
        None — the search for a working TCP port is still in progress.
        False — all gateway ports have been checked, but connectivity has not been confirmed.

        At most one TCP connection attempt is made per call to
        limit event loop blocking.
        """
        if not self.enable_timeout_control:
            return True

        if self.client is None or not self.client.is_connected():
            self._ports_checked = 0
            return False

        now = ticks_ms()
        if (
            self._last_ping is not None
            and ticks_diff(now, self._last_ping) < self._ping_interval
        ):
            # MQTT or a previous TCP check recently confirmed connectivity.
            self._ports_checked = 0
            return True

        if not self.gateway:
            self.set_gateway()
        if not self.gateway:
            self._ports_checked = 0
            return False

        # Check the previously discovered working port first.
        if self._gateway_port is not None:
            port = self._gateway_port
            self._gateway_port = None
            try:
                self._check_gateway_port(port)
                self._gateway_port = port
                self._ports_checked = 0
                self.ping_update()
                return True
            except Exception as exc:
                if self.debug:
                    print("Gateway TCP check failed:", port, exc)
                try:
                    self._port_index = (self.GATEWAY_PORTS.index(port) + 1) % len(self.GATEWAY_PORTS)
                except ValueError:
                    self._port_index = 0
                # The saved port has already been checked; check the remaining ports.
                self._ports_checked = 1
                return None

        port = self.GATEWAY_PORTS[self._port_index]
        try:
            self._check_gateway_port(port)
            self._gateway_port = port
            self._ports_checked = 0
            self.ping_update()
            return True
        except Exception as exc:
            if self.debug:
                print("Gateway TCP check failed:", port, exc)

            self._port_index = (self._port_index + 1) % len(self.GATEWAY_PORTS)
            self._ports_checked += 1

            if self._ports_checked >= len(self.GATEWAY_PORTS):
                self._ports_checked = 0
                return False

            return None

    def _check_gateway_port(self, port):
        sock = None
        try:
            sock = socket.socket()
            sock.settimeout(self.PING_TIMEOUT / 1000)
            sock.connect((self.gateway, port))
        finally:
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass

    def ready_sta(self):
        return (
            self.client is not None
            and self.client.is_connected()
            and not self.timeout_expired()
        )

    def timeout_expired(self):
        if not self.enable_timeout_control:
            return False

        if self._last_ping is None:
            return True
        return ticks_diff(ticks_ms(), self._last_ping) > self.WLAN_TIMEOUT

    async def reconnect(self):
        if self.client is None:
            return False

        if self.debug:
            print("Soft restarting WiFi.")

        if self._fail < self.FAIL_SOFT:
            if await self.client.reconnect():
                return True

        if self.FAIL_SOFT <= self._fail < self.FAIL_RESET:
            if self.debug:
                print("Hard restarting WiFi.")
            if await self.client.reconnect(hard=True):
                return True

        if self._fail >= self.FAIL_RESET:
            self.reboot()

        if self.FAIL_BACKOFF <= self._fail < self.FAIL_RESET:
            self._reconnect = min(self._reconnect * 2, self.MAX_RECONNECT)

        self._fail += 1
        return False

    def reset_reconnect(self):
        self._fail = 0
        self._loss_started = None
        self._reconnect = self.WLAN_RECONNECT

    def ping_update(self):
        # MQTT confirmation cancels the pending TCP port search.
        if not self.enable_timeout_control:
            return

        self._last_ping = ticks_ms()
        self._ports_checked = 0

    async def scan(self):
        if self.client is None:
            return ()
        return self.client.scan()

    async def connect(self, ssid=None, password=None):
        if self.client is None:
            return False
        return await self.client.connect(ssid, password)
