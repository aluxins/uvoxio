import ujson
import os
import utime
import uhashlib
from cryptolib import aes
from urandom import getrandbits
from ubinascii import hexlify
from machine import unique_id

from uvoxio.core.base_settings import BaseSettings
from uvoxio.core.helpers import makedirs


class SecureConfig(BaseSettings):
    """
    Библиотека системы хранения конфигурации.

    Особенности:
        - AES-CBC шифрование
        - HMAC-SHA256 проверка целостности
        - PBKDF2-подобное усиление ключа
        - wear-leveling (кольцо файлов)
        - dual-config + crash recovery
        - atomic write
        - защита от rollback (counter)
        - кэш в RAM
        - ограничение записи во flash

    Использование:
        config = SecureConfig("config", "device_secret_password")
        config.set("wifi_ssid", "HomeWiFi")
        config.set("wifi_pass", "12345678")
        print(config.get("wifi_ssid"))

    Структура зашифрованного файла:
        [16B salt]
        [16B IV]
        [ciphertext]
        [32B HMAC]

    Как выглядят файлы во flash:
        config_0.sec
        config_1.sec
        config_2.sec
        config_3.sec

    Каждая запись идёт в следующий слот. Память flash изнашивается в 4 раза медленнее (wear-leveling).
    Если питание пропало при записи, config_2.sec.tmp будет проигнорирован. Загрузится последний валидный слот (Crash recovery).
    Каждый конфиг содержит _counter. Система выбирает самый новый (Rollback защита).
    """

    VERSION = 1
    SLOT_COUNT = 4 # Количество слотов.
    SAVE_INTERVAL = 10 # Интервал сохранения.

    def __init__(self, config, debug=False):
        """

        Args:
            config (dict): Словарь конфигурации устройства.
            debug:
        """

        self.default = config.get("settings", {})
        self.prefix = config.get("prefix", "")
        self.path = config.get("path", "")
        self.password = self.password(config.get("salt", ""))
        self.debug = debug

        self._dirty = False
        self._last_save = 0

        self._salt = None
        self._aes_key = None
        self._hmac_key = None

        self.data = {}
        self.counter = 0
        self.slot = 0

        self._config_init()

    def _config_init(self):

        self._makedirs(self.path)

        self._load_or_create()

        for key, value in self.default.items():
            if not self.get(key):
                self.set(key, value)

        utime.sleep_ms(100)

        if self.debug: print(self.data)


    # ------------------------------------------------
    # HMAC-SHA256
    # ------------------------------------------------
    def hmac_sha256(self, key, msg):

        block = 64

        if len(key) > block:
            h = uhashlib.sha256()
            h.update(key)
            key = h.digest()

        key = key + b'\x00' * (block - len(key))

        o_key_pad = bytes((x ^ 0x5c) for x in key)
        i_key_pad = bytes((x ^ 0x36) for x in key)

        inner = uhashlib.sha256()
        inner.update(i_key_pad + msg)

        outer = uhashlib.sha256()
        outer.update(o_key_pad + inner.digest())

        return outer.digest()

    # ------------------------------------------------
    # random
    # ------------------------------------------------

    def _rand(self, n):
        b = bytearray(n)
        for i in range(n):
            b[i] = getrandbits(8)
        return bytes(b)

    # ------------------------------------------------
    # PBKDF2-lite
    # ------------------------------------------------

    def _kdf(self, password, salt, tag, rounds=2000):

        data = password + salt + tag

        for _ in range(rounds):
            h = uhashlib.sha256()
            h.update(data)
            data = h.digest()

        return data[:16]

    # ------------------------------------------------
    # padding
    # ------------------------------------------------

    def _pad(self, d):
        p = 16 - len(d) % 16
        return d + bytes([p]) * p

    def _unpad(self, d):
        return d[:-d[-1]]

    # ------------------------------------------------
    # encrypt
    # ------------------------------------------------

    def _encrypt(self, raw):

        iv = self._rand(16)

        cipher = aes(self._aes_key, 2, iv)

        enc = cipher.encrypt(self._pad(raw))

        mac = self.hmac_sha256(self._hmac_key, iv + enc)

        return iv + enc + mac

    # ------------------------------------------------
    # decrypt
    # ------------------------------------------------

    def _decrypt(self, raw):

        iv = raw[:16]
        mac = raw[-32:]
        enc = raw[16:-32]

        check = self.hmac_sha256(self._hmac_key, iv + enc)

        if mac != check:
            raise ValueError("Integrity error")

        cipher = aes(self._aes_key, 2, iv)

        dec = cipher.decrypt(enc)

        return self._unpad(dec)

    # ------------------------------------------------
    # slots
    # ------------------------------------------------

    def _slot_file(self, n):
        return "%s%s%d.sec" % (self.path + "/" if self.path else "", self.prefix + "_" if self.prefix else "", n)

    # ------------------------------------------------
    # load newest slot
    # ------------------------------------------------

    def _load_or_create(self):

        best = None
        best_counter = -1

        for i in range(self.SLOT_COUNT):

            f = self._slot_file(i)

            if not self._file_exists(f):
                continue

            try:
                with open(f, "rb") as fp:
                    blob = fp.read()

                salt = blob[:16]

                aes_key = self._kdf(self.password, salt, b"aes")
                hmac_key = self._kdf(self.password, salt, b"hmac")

                self._aes_key = aes_key
                self._hmac_key = hmac_key

                raw = self._decrypt(blob[16:])

                obj = ujson.loads(raw)

                c = obj.get("_counter", 0)

                if c > best_counter:
                    best_counter = c
                    best = (i, salt, obj)

            except:
                pass

        if best:

            self.slot, self._salt, self.data = best
            self.counter = best_counter

            self._aes_key = self._kdf(self.password, self._salt, b"aes")
            self._hmac_key = self._kdf(self.password, self._salt, b"hmac")

        else:

            self._salt = self._rand(16)

            self._aes_key = self._kdf(self.password, self._salt, b"aes")
            self._hmac_key = self._kdf(self.password, self._salt, b"hmac")

            self.data = {"_version": self.VERSION}
            self.counter = 0

            self._write()

    # ------------------------------------------------
    # write next slot
    # ------------------------------------------------

    def _write(self):
        try:
            self.counter += 1

            self.data["_counter"] = self.counter

            raw = ujson.dumps(self.data).encode()

            enc = self._encrypt(raw)

            blob = self._salt + enc

            self.slot = (self.slot + 1) % self.SLOT_COUNT

            name = self._slot_file(self.slot)
            tmp = name + ".tmp"
            with open(tmp, "wb") as f:
                f.write(blob)

            os.rename(tmp, name)
            self._dirty = False
            self._last_save = utime.time()

            return True

        except:
            return False

    # ------------------------------------------------
    # public save
    # ------------------------------------------------

    def save(self, force=False):
        now = utime.time()
        
        if not force:

            if not self._dirty:
                return False

            if now - self._last_save < self.SAVE_INTERVAL:
                return False

        return self._write()

    # ------------------------------------------------
    # api
    # ------------------------------------------------

    def get(self, k, default=None):
        return self.data.get(k, default)

    def set(self, k, v):
        current = self.data.get(k)

        if isinstance(current, list):
            if v in current:
                return False
            current.append(v)

        else:
            if current == v:
                return False
            self.data[k] = v

        self._dirty = True
        return self.save(True)

    def delete(self, k):

        if k in self.data:

            del self.data[k]

            self._dirty = True
            self.save(True)

    def delete_item(self, k, v):
        current = self.data.get(k)

        if isinstance(current, list) and v in current:

                current.remove(v)

                self._dirty = True
                self.save(True)

    # ------------------------------------------------
    # checking if a file exists
    # ------------------------------------------------

    def _file_exists(self, file_path):
        directory = '/' if '/' not in file_path else file_path.rsplit('/', 1)[0]
        files = os.listdir(directory)
        file_name = file_path.split('/')[-1]
        return file_name in files

    # ------------------------------------------------
    # create a directory tree to store configuration files.
    # ------------------------------------------------

    @staticmethod
    def _makedirs(path):

        try:
            makedirs(path)

        except:
            pass

    # ------------------------------------------------
    # The secret password for encrypting device configuration
    # files is a combination of the device’s unique_id + salt.
    # ------------------------------------------------

    @staticmethod
    def password(salt):

        uid = unique_id()
        h = uhashlib.sha256(uid + salt)
        return hexlify(h.digest())