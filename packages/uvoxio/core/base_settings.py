class BaseSettings:
    """
    Base class for user-configurable device settings that can be modified and persisted.
    """

    def get(self, key, default=None):
        raise NotImplementedError

    def set(self, key, value):
        raise NotImplementedError

    def delete(self, key):
        raise NotImplementedError

    def delete_item(self, key, value):
        raise NotImplementedError

    def save(self, force=False):
        raise NotImplementedError