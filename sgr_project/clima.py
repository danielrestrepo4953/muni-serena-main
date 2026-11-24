"""Clima actual para la delegación activa (Open-Meteo, sin API key)."""

import json
from urllib.parse import urlencode
from urllib.request import urlopen

from django.core.cache import cache
from django.utils import timezone

CACHE_SECONDS = 1800
TIMEOUT = 4

_DESCRIPCIONES = {
    0: ('Despejado', 'bi-sun'),
    1: ('Mayormente despejado', 'bi-sun'),
    2: ('Parcialmente nublado', 'bi-cloud-sun'),
    3: ('Nublado', 'bi-cloud'),
    45: ('Niebla', 'bi-cloud-fog2'),
    48: ('Niebla con escarcha', 'bi-cloud-fog2'),
    51: ('Llovizna leve', 'bi-cloud-drizzle'),
    53: ('Llovizna', 'bi-cloud-drizzle'),
    55: ('Llovizna intensa', 'bi-cloud-drizzle'),
    61: ('Lluvia leve', 'bi-cloud-rain'),
    63: ('Lluvia', 'bi-cloud-rain'),
    65: ('Lluvia intensa', 'bi-cloud-rain-heavy'),
    71: ('Nieve leve', 'bi-cloud-snow'),
    73: ('Nieve', 'bi-cloud-snow'),
    75: ('Nieve intensa', 'bi-cloud-snow'),
    80: ('Chubascos', 'bi-cloud-rain'),
    81: ('Chubascos', 'bi-cloud-rain'),
    82: ('Chubascos intensos', 'bi-cloud-rain-heavy'),
    95: ('Tormenta', 'bi-cloud-lightning-rain'),
    96: ('Tormenta con granizo', 'bi-cloud-lightning-rain'),
    99: ('Tormenta con granizo', 'bi-cloud-lightning-rain'),
}


def descripcion_clima(codigo):
    return _DESCRIPCIONES.get(int(codigo or 0), ('Sin información', 'bi-cloud'))


def obtener_clima(latitud, longitud):
    """Devuelve el clima actual o None si la API no responde."""
    clave = f'clima:{round(float(latitud), 4)}:{round(float(longitud), 4)}'
    guardado = cache.get(clave)
    if guardado is not None:
        return guardado

    parametros = urlencode({
        'latitude': latitud,
        'longitude': longitud,
        'current': 'temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m',
        'timezone': 'America/Santiago',
    })
    try:
        # URL fija a la API pública de Open-Meteo (https).
        with urlopen(f'https://api.open-meteo.com/v1/forecast?{parametros}', timeout=TIMEOUT) as respuesta:  # nosec B310
            datos = json.load(respuesta)
        actual = datos['current']
        descripcion, icono = descripcion_clima(actual.get('weather_code'))
        clima = {
            'temperatura': round(actual.get('temperature_2m', 0)),
            'humedad': actual.get('relative_humidity_2m'),
            'viento': round(actual.get('wind_speed_10m', 0), 1),
            'descripcion': descripcion,
            'icono': icono,
            'actualizado': timezone.localtime().strftime('%H:%M'),
        }
        cache.set(clave, clima, CACHE_SECONDS)
        return clima
    except (OSError, KeyError, TypeError, ValueError):
        return None
