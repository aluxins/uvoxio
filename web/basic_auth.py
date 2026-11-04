from ubinascii import a2b_base64, hexlify
from hashlib import sha256
import utime

"""
Basic Authenticate.
"""


class BasicAuth:
    MAX_ATTEMPTS = 5  # максимальное количество неудачных попыток авторизации.
    BLOCK_TIME = 30  # блокировка авторизации в секундах.

    def __init__(self, user, password, password_hashing=False):
        self._attempts = {}  # {ip: (count, last_time)} - хранилище неуспешных попыток авторизации.
        self._user = user
        self._password = password
        self._password_hashing = password_hashing

    def check(self, header):
        """
        Безопасная проверка HTTP Basic авторизации.

        Args:
            header: заголовок Authorization, который передает клиент.
        """

        if not header:
            return False

        # защита от очень длинных заголовков
        if len(header) > 200:
            return False

        if not header.startswith("Basic "):
            return False

        try:
            decoded = a2b_base64(header[6:]).decode()
        except Exception as e:
            print(e)
            return False

        if ":" not in decoded:
            return False

        username, password = decoded.split(":", 1)

        # сравнение пользователя
        if not self._secure_compare(username, self._user):
            return False

        # сравнение хеша пароля
        password_hash = self.hash_password(password)

        return self._secure_compare(password_hash, self._password)

    def _secure_compare(self, a, b):
        """
        Защищённое сравнение строк (защита от timing attack).
        """
        if len(a) != len(b):
            return False

        result = 0
        for x, y in zip(a, b):
            result |= ord(x) ^ ord(y)

        return result == 0

    def hash_password(self, password):
        if self._password_hashing:
            h = sha256(password.encode())
            return hexlify(h.digest()).decode()
        return password

    def is_blocked(self, ip):
        if ip not in self._attempts:
            return False

        count, last_time = self._attempts[ip]

        if count >= self.MAX_ATTEMPTS:
            if utime.time() - last_time < self.BLOCK_TIME:
                return True
            else:
                # сброс после блокировки
                self._attempts[ip] = (0, 0)
        return False

    def register_fail(self, ip):
        now = utime.time()
        count, _ = self._attempts.get(ip, (0, 0))
        self._attempts[ip] = (count + 1, now)
        self._keep_top()

    def _register_success(self, ip):
        if ip in self._attempts:
            del self._attempts[ip]

    def _keep_top(self, n=50):
        while len(self._attempts) > n:
            oldest = min(self._attempts, key=lambda k: self._attempts[k][1])
            del self._attempts[oldest]
