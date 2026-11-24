from django.db import migrations

from sgr_project.crypto import huella_rut


def recalcular_huellas(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    CasoSocial = apps.get_model('atencion_social', 'CasoSocial')
    for caso in CasoSocial.objects.using(db_alias).only('id', 'rut_vecino').iterator():
        nuevo = huella_rut(caso.rut_vecino)
        if caso.rut_vecino_hash != nuevo:
            CasoSocial.objects.using(db_alias).filter(pk=caso.pk).update(
                rut_vecino_hash=nuevo,
            )


class Migration(migrations.Migration):

    dependencies = [
        ('atencion_social', '0009_alter_casosocial_organizacion'),
    ]

    operations = [
        migrations.RunPython(recalcular_huellas, migrations.RunPython.noop),
    ]
