"""Coordenadas y URL de imagen satelital de las delegaciones municipales."""

import math
from urllib.parse import urlencode

import unicodedata


def normalizar(texto):
    texto = unicodedata.normalize('NFKD', str(texto or '')).encode('ascii', 'ignore').decode()
    return ' '.join(texto.lower().split())


COORDENADAS_COMUNA = {
    'la serena': (-29.9027, -71.2519),
    'coquimbo': (-29.9533, -71.3436),
    'ovalle': (-30.6011, -71.1990),
    'illapel': (-31.6333, -71.1667),
    'los vilos': (-31.9135, -71.5031),
    'vicuna': (-30.0322, -70.7081),
    'andacollo': (-30.2303, -71.0853),
    'salamanca': (-31.7792, -70.9667),
    'combarbala': (-31.1803, -71.0036),
    'monte patria': (-30.6947, -70.9572),
    'punitaqui': (-30.8333, -71.2667),
    'rio hurtado': (-30.2703, -70.7006),
    'la higuera': (-29.9692, -71.2308),
}

COORDENADAS_DELEGACION = (
    ('avenida del mar', -29.9282, -71.2937),
    ('costanera', -29.9053, -71.2627),
    ('centro', -29.9027, -71.2519),
    ('perales', -29.9193, -71.2412),
    ('juan pablo', -29.9098, -71.2365),
    ('juan pavblo', -29.9098, -71.2365),
    ('antena', -29.9154, -71.2185),
    ('la florida', -29.9154, -71.2185),
    ('pampa', -29.8902, -71.2557),
    ('companias', -29.8831, -71.2403),
    ('rural', -29.9180, -71.2050),
)


def coordenadas_de_comuna(comuna):
    return COORDENADAS_COMUNA.get(normalizar(comuna), COORDENADAS_COMUNA['la serena'])


def coordenadas_de_delegacion(nombre, comuna):
    clave = normalizar(nombre)
    for fragmento, latitud, longitud in COORDENADAS_DELEGACION:
        if fragmento in clave:
            return latitud, longitud
    return coordenadas_de_comuna(comuna)


def url_satelital(latitud, longitud, ancho=1200, alto=600, metros_por_pixel=4):
    """Imagen satelital (Esri World Imagery) centrada en las coordenadas."""
    ancho_m = ancho * metros_por_pixel
    alto_m = alto * metros_por_pixel
    delta_lat = (alto_m / 2) / 111320
    delta_lon = (ancho_m / 2) / (111320 * math.cos(math.radians(latitud)))
    bbox = (
        f'{longitud - delta_lon:.6f},{latitud - delta_lat:.6f},'
        f'{longitud + delta_lon:.6f},{latitud + delta_lat:.6f}'
    )
    parametros = urlencode({
        'bbox': bbox,
        'bboxSR': 4326,
        'imageSR': 4326,
        'size': f'{ancho},{alto}',
        'format': 'jpg',
        'f': 'image',
    }, safe=',')
    return (
        'https://server.arcgisonline.com/ArcGIS/rest/services/'
        f'World_Imagery/MapServer/export?{parametros}'
    )
