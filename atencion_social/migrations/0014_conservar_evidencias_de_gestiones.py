from django.db import migrations, models


def conservar_evidencias(apps, schema_editor):
    Etapa = apps.get_model('atencion_social', 'AtencionCaso')
    db = schema_editor.connection.alias
    for etapa in Etapa._base_manager.using(db).exclude(evidencia_id=None).iterator():
        etapa.evidencias.add(etapa.evidencia_id)


class Migration(migrations.Migration):
    dependencies = [('atencion_social', '0013_atencioncaso_evidencias')]
    operations = [
        migrations.RunPython(conservar_evidencias, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='atencioncaso', name='ingresa_tubo',
            field=models.BooleanField(
                'Ingresa al tubo de trabajo', default=False,
                help_text='Al marcarlo, se abre el formulario de compromiso en la agenda colectiva.',
            ),
        ),
    ]
