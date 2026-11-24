from django.db import migrations

from sgr_project.crypto import huellas_prefijos_rut


def crear_prefijos(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    Vecino = apps.get_model('vecinosApp', 'Vecino')
    VecinoRutPrefijo = apps.get_model('vecinosApp', 'VecinoRutPrefijo')
    lote = []

    for vecino in Vecino.objects.using(db_alias).only('id', 'rut').iterator():
        lote.extend(
            VecinoRutPrefijo(vecino_id=vecino.pk, longitud=longitud, huella=huella)
            for longitud, huella in huellas_prefijos_rut(vecino.rut)
        )
        if len(lote) >= 1000:
            VecinoRutPrefijo.objects.using(db_alias).bulk_create(lote)
            lote = []

    if lote:
        VecinoRutPrefijo.objects.using(db_alias).bulk_create(lote)


class Migration(migrations.Migration):
    dependencies = [
        ('vecinosApp', '0012_vecinorutprefijo'),
    ]

    operations = [
        migrations.RunPython(crear_prefijos, migrations.RunPython.noop),
    ]