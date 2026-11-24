from decimal import Decimal
import unicodedata

from django.db import migrations

UBICACIONES = (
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
LA_SERENA = (-29.9027, -71.2519)


def normalizar(texto):
    texto = unicodedata.normalize('NFKD', str(texto or '')).encode('ascii', 'ignore').decode()
    return ' '.join(texto.lower().split())


def geolocalizar(apps, schema_editor):
    Delegacion = apps.get_model('gestion_institucional', 'Delegacion')
    for delegacion in Delegacion.objects.filter(latitud__isnull=True):
        clave = normalizar(delegacion.nombre)
        latitud, longitud = LA_SERENA
        for fragmento, lat, lon in UBICACIONES:
            if fragmento in clave:
                latitud, longitud = lat, lon
                break
        Delegacion.objects.filter(pk=delegacion.pk).update(
            latitud=Decimal(str(latitud)),
            longitud=Decimal(str(longitud)),
        )


def limpiar(apps, schema_editor):
    Delegacion = apps.get_model('gestion_institucional', 'Delegacion')
    Delegacion.objects.update(latitud=None, longitud=None)


class Migration(migrations.Migration):

    dependencies = [
        ('gestion_institucional', '0010_delegacion_latitud_delegacion_longitud'),
    ]

    operations = [
        migrations.RunPython(geolocalizar, limpiar),
    ]
