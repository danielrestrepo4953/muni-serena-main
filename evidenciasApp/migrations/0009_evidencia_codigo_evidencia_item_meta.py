import django.db.models.deletion
from django.db import migrations, models


def backfill_codigos(apps, schema_editor):
    from sgr_project.codigos import generar_codigo

    Evidencia = apps.get_model('evidenciasApp', 'Evidencia')
    for evidencia in Evidencia.objects.all():
        evidencia.codigo = generar_codigo('EVI')
        evidencia.save(update_fields=['codigo'])


class Migration(migrations.Migration):

    dependencies = [
        ('configurarMetasApp', '0007_periodo_cerrado_por_periodo_delegacion_and_more'),
        ('evidenciasApp', '0008_evidencia_compromiso_evidencia_origen_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='evidencia',
            name='codigo',
            field=models.CharField(blank=True, default='', editable=False, max_length=40, verbose_name='Código de evidencia'),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='evidencia',
            name='item_meta',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='evidencias', to='configurarMetasApp.itemmeta', verbose_name='Ítem de meta al que aporta'),
        ),
        migrations.RunPython(backfill_codigos, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='evidencia',
            name='codigo',
            field=models.CharField(blank=True, editable=False, max_length=40, unique=True, verbose_name='Código de evidencia'),
        ),
    ]
