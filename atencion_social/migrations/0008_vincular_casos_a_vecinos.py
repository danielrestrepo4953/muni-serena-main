from django.db import migrations

from sgr_project.crypto import huella_rut, normalizar_rut


def vincular_coincidencias_unicas(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    Vecino = apps.get_model('vecinosApp', 'Vecino')
    CasoSocial = apps.get_model('atencion_social', 'CasoSocial')
    vecinos_por_rut = {}

    for vecino in Vecino.objects.using(db_alias).only(
        'id', 'rut', 'nombre', 'direccion', 'telefono',
    ).iterator():
        normalizado = normalizar_rut(vecino.rut)
        if normalizado:
            vecinos_por_rut.setdefault(normalizado, []).append(vecino)

    for caso in CasoSocial.objects.using(db_alias).filter(vecino__isnull=True).only(
        'id', 'rut_vecino',
    ).iterator():
        coincidencias = vecinos_por_rut.get(normalizar_rut(caso.rut_vecino), [])
        if len(coincidencias) != 1:
            continue

        vecino = coincidencias[0]
        CasoSocial.objects.using(db_alias).filter(pk=caso.pk).update(
            vecino_id=vecino.pk,
            rut_vecino=vecino.rut,
            rut_vecino_hash=huella_rut(vecino.rut),
            nombre_vecino=vecino.nombre,
            direccion=vecino.direccion,
            telefono=vecino.telefono,
        )


class Migration(migrations.Migration):
    dependencies = [
        ('atencion_social', '0007_casosocial_legacy_id_casosocial_vecino_and_more'),
        ('vecinosApp', '0013_backfill_vecino_rut_prefijos'),
    ]

    operations = [
        migrations.RunPython(vincular_coincidencias_unicas, migrations.RunPython.noop),
    ]