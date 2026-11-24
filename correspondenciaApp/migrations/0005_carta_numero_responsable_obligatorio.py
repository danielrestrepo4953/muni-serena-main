import django.db.models.deletion
from django.db import migrations, models


def exigir_limpieza_de_cartas(apps, schema_editor):
    Carta = apps.get_model('correspondenciaApp', 'Carta')
    if Carta.objects.using(schema_editor.connection.alias).exists():
        raise RuntimeError(
            'Hay cartas registradas. La actualización reemplaza el N° libre por el ID '
            'autoincremental y hace obligatorio el responsable; revisa la vista previa y '
            'ejecuta `python manage.py limpiar_cartas_legacy --apply` antes de migrar.'
        )


class Migration(migrations.Migration):

    dependencies = [
        ('correspondenciaApp', '0004_carta_compromiso_unico'),
    ]

    operations = [
        migrations.RunPython(
            exigir_limpieza_de_cartas,
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.RemoveField(
            model_name='carta',
            name='numero',
        ),
        migrations.AlterField(
            model_name='carta',
            name='territorio',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='cartas',
                to='gestion_institucional.delegacion',
                verbose_name='Territorio / Delegación',
            ),
        ),
        migrations.AlterField(
            model_name='carta',
            name='responsable',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='cartas',
                to='ficha_desempeno.funcionario',
                verbose_name='Responsable',
            ),
        ),
    ]
