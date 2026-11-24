import django.db.models.deletion
from django.db import migrations, models


def exigir_limpieza_de_cartas(apps, schema_editor):
    Carta = apps.get_model('correspondenciaApp', 'Carta')
    if Carta.objects.using(schema_editor.connection.alias).exists():
        raise RuntimeError(
            'Hay cartas históricas. Ejecuta primero '
            '`python manage.py limpiar_cartas_legacy --apply`; los compromisos de Agenda '
            'y archivos adjuntos se conservarán.'
        )


class Migration(migrations.Migration):

    dependencies = [
        ('correspondenciaApp', '0003_carta_compromiso'),
    ]

    operations = [
        migrations.RunPython(
            exigir_limpieza_de_cartas,
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.AddField(
            model_name='carta',
            name='compromiso_creado_automaticamente',
            field=models.BooleanField(
                default=False,
                editable=False,
                verbose_name='Compromiso creado automáticamente',
            ),
        ),
        migrations.AlterField(
            model_name='carta',
            name='compromiso',
            field=models.OneToOneField(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='carta',
                to='agenda_colectiva.compromiso',
                verbose_name='Compromiso asociado',
            ),
        ),
    ]
