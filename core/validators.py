from math import isfinite

from django.core.exceptions import ValidationError


def validate_position(value):
    if not isinstance(value, dict) or not set(value) <= {"lat", "lon"}:
        raise ValidationError('Укажите координаты в формате {"lat": 59.91, "lon": 30.28}.')
    for key, bound in (("lat", 90), ("lon", 180)):
        n = value.get(key)
        if type(n) not in (int, float) or not -bound <= n <= bound or not isfinite(n):
            raise ValidationError(f"Укажите {key} в пределах от −{bound} до {bound}.")
