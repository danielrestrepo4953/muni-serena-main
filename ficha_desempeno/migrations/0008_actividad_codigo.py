import django.db.models
from django.db import migrations, models

from sgr_project.codigos import generar_codigo


def backfill_codigos(apps, schema_editor):
    Actividad = apps.get_model('ficha_desempeno', 'Actividad')
    for actividad in Actividad.objects.using(schema_editor.connection.alias).filter(codigo=''):
        actividad.codigo = generar_codigo('ACT')
        actividad.save(update_fields=['codigo'])


class Migration(migrations.Migration):

    dependencies = [
        ('ficha_desempeno', '0007_reconocimiento'),
    ]

    operations = [
        migrations.AddField(
            model_name='actividad',
            name='codigo',
            field=models.CharField(blank=True, default='', editable=False, max_length=40, verbose_name='Código de verificación'),
        ),
        migrations.RunPython(backfill_codigos, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='actividad',
            name='codigo',
            field=models.CharField(blank=True, editable=False, max_length=40, unique=True, verbose_name='Código de verificación'),
        ),
    ]
