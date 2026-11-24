from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('vecinosApp', '0006_juntavecinal_socios_activos'),
    ]

    operations = [
        migrations.AlterField(
            model_name='juntavecinal',
            name='socios_activos',
            field=models.PositiveIntegerField(blank=True, null=True, verbose_name='Socios activos'),
        ),
        migrations.AddField(
            model_name='juntavecinal',
            name='fecha_constitucion',
            field=models.DateField(blank=True, null=True, verbose_name='Fecha de constitución'),
        ),
        migrations.AddField(
            model_name='juntavecinal',
            name='fecha_inscripcion',
            field=models.DateField(blank=True, null=True, verbose_name='Fecha de inscripción en registro'),
        ),
        migrations.AddField(
            model_name='juntavecinal',
            name='numero_registro_directorio',
            field=models.CharField(blank=True, max_length=60, verbose_name='N° registro directorio'),
        ),
    ]
