from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('catalogosApp', '0005_unidad_areaapoyo_tipoatencion_unidad'),
        ('correspondenciaApp', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='carta',
            name='numero',
            field=models.CharField(blank=True, max_length=20, verbose_name='N° de carta'),
        ),
        migrations.AddField(
            model_name='carta',
            name='fono_contacto',
            field=models.CharField(blank=True, max_length=30, verbose_name='Fono de contacto'),
        ),
        migrations.AddField(
            model_name='carta',
            name='fecha_actividad',
            field=models.DateField(blank=True, null=True, verbose_name='Fecha de la actividad'),
        ),
        migrations.AddField(
            model_name='carta',
            name='encargado_seguimiento',
            field=models.CharField(blank=True, max_length=150, verbose_name='Encargado de seguimiento'),
        ),
        migrations.AddField(
            model_name='carta',
            name='pronunciamiento',
            field=models.CharField(blank=True, max_length=150, verbose_name='Pronunciamiento'),
        ),
        migrations.AddField(
            model_name='carta',
            name='derivada_a',
            field=models.CharField(blank=True, max_length=150, verbose_name='Derivada a'),
        ),
        migrations.AddField(
            model_name='carta',
            name='unidad',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name='cartas', to='catalogosApp.unidad', verbose_name='Unidad',
            ),
        ),
        migrations.AddField(
            model_name='carta',
            name='observacion',
            field=models.TextField(blank=True, verbose_name='Observación'),
        ),
        migrations.AddField(
            model_name='carta',
            name='estatus',
            field=models.CharField(blank=True, max_length=30, verbose_name='Estatus'),
        ),
    ]
