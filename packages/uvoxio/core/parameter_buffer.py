"""
Runtime parameter buffer.
"""


class ParameterBuffer:
    def __init__(self, debug):
        self._debug = debug
        self._data = {}

    def set(self, k, v):
        if self.get(k) != v:
            self._data[k] = v
            if self._debug: print("Set parameter buffer", k, v)
            return True
        return False

    def get(self, k, default=None):
        return self._data.get(k, default)

    def all(self):
        return self._data

    def exists(self, k):
        return k in self._data
