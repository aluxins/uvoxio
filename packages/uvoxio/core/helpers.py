import os
import gc
import esp32
from ubinascii import hexlify
from hashlib import sha256
from machine import unique_id


def version_compare(new: str, old: str):
    """
    Сравнение версий.
    NEW > OLD = True
    """
    p1 = new.split('.')
    p2 = old.split('.')

    for i in range(max(len(p1), len(p2))):
        a = int(p1[i]) if i < len(p1) else 0
        b = int(p2[i]) if i < len(p2) else 0
        if a != b:
            return a > b

    return False


def percentage_difference(number1: int | float, number2: int | float, precision: int | None = None) -> int | float:
    """
    Процент отклонения первого числа от второго.

    Args:
        number1: первое число
        number2: второе число
        precision: необязательный параметр, указывающий количество знаков после запятой

    Returns:
        int | float:
            Если precision не указан или None, функция возвращает целое число (int).
            В противном случае возвращает число с плавающей точкой (float).

    """
    if number1 == number2:
        return 0  # Если числа равны, процентная разница равна 0
    diff = abs(
        (number1 - number2) / ((number1 + number2) / 2)
    ) * 100
    return round(diff) if precision is None else round(diff, precision)


def makedirs(path):
    """
    Создать каталог со всеми отсутствующими
    родительскими директориями.
    """

    parts = path.split("/")

    current = ""

    for part in parts:

        if not part:
            continue

        current += "/" + part

        try:
            os.listdir(current)

        except OSError:

            try:
                os.mkdir(current)

            except OSError as e:
                raise RuntimeError(
                    f"Error creating the directory '{current}': {e}"
                )


def hash_sha256(text):
    h = sha256(text.encode())
    return hexlify(h.digest()).decode()


def device_id():
    """
    Уникальный идентификатор устройства.

    Returns (str):

    """

    return unique_id().hex() # "".join("{:02X}".format(b) for b in unique_id())

def print_heap(label):

    print("\n--- %s ---" % label)
    print("MicroPython:", gc.mem_free())

    for index, item in enumerate(esp32.idf_heap_info(esp32.HEAP_DATA)):
        total, free, largest, minimum = item
        print(
            "Heap %d: total=%d free=%d largest=%d min=%d"
            % (index, total, free, largest, minimum)
        )

def deep_update(d1, d2):
    """
    Объединение двух словарей.
    Обновляется первый словарь.
    """
    for k, v in d2.items():
        if k in d1 and isinstance(d1[k], dict) and isinstance(v, dict):
            deep_update(d1[k], v)
        else:
            d1[k] = v
    return d1