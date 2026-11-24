from django.db import migrations, models


def asignar_todas_las_delegaciones(apps, schema_editor):
    Periodo = apps.get_model('configurarMetasApp', 'Periodo')
    Delegacion = apps.get_model('gestion_institucional', 'Delegacion')
    db_alias = schema_editor.connection.alias
    delegacion_ids = list(
        Delegacion.objects.using(db_alias).values_list('pk', flat=True)
    )
    for periodo in Periodo.objects.using(db_alias).all().iterator():
        periodo.delegaciones.db_manager(db_alias).add(*delegacion_ids)


class Migration(migrations.Migration):

    dependencies = [
        ('configurarMetasApp', '0008_periodo_delegaciones'),
        ('gestion_institucional', '0011_geolocalizar_delegaciones'),
    ]

    operations = [
        migrations.AlterField(
            model_name='periodo',
            name='delegaciones',
            field=models.ManyToManyField(
                blank=False,
                help_text='Relación técnica mantenida con todas las delegaciones; la aplicación del período es general.',
                related_name='periodos',
                to='gestion_institucional.delegacion',
                verbose_name='Delegaciones',
            ),
        ),
        migrations.RunPython(asignar_todas_las_delegaciones, migrations.RunPython.noop),
    ]
