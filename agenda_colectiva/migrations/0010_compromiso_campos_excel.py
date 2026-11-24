from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('catalogosApp', '0005_unidad_areaapoyo_tipoatencion_unidad'),
        ('agenda_colectiva', '0009_compromiso_version'),
    ]

    operations = [
        migrations.AddField(
            model_name='compromiso',
            name='fecha_solicitud',
            field=models.DateField(blank=True, null=True, verbose_name='Fecha de solicitud'),
        ),
        migrations.AddField(
            model_name='compromiso',
            name='tipo_tubo',
            field=models.CharField(
                choices=[('Territorio', 'Territorio'), ('Companias', 'Compañías'),
                         ('Antena', 'Antena'), ('Cartas', 'Cartas')],
                default='Territorio', max_length=20, verbose_name='Tipo de tubo',
            ),
        ),
        migrations.AddField(
            model_name='compromiso',
            name='ambito',
            field=models.CharField(
                blank=True, choices=[('INT', 'Interno'), ('EXT', 'Externo')],
                max_length=3, verbose_name='Ámbito',
            ),
        ),
        migrations.AddField(
            model_name='compromiso',
            name='mes_com',
            field=models.CharField(blank=True, max_length=20, verbose_name='Mes de compromiso'),
        ),
        migrations.AddField(
            model_name='compromiso',
            name='unidad',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name='compromisos', to='catalogosApp.unidad', verbose_name='Unidad',
            ),
        ),
        migrations.AddField(
            model_name='compromiso',
            name='codigo_verificacion_foto',
            field=models.CharField(blank=True, max_length=60, verbose_name='Código de verificación fotográfica'),
        ),
    ]
