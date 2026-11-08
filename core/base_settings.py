class BaseSettings:
    """
    Базовый класс для пользовательских настроек устройства, которые можно изменять и сохранять.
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