from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('ficha_desempeno', '0011_reconocimiento_valor_semaforoajuste'),
    ]

    operations = [
        migrations.AddField(
            model_name='actividad',
            name='avance_aplicado',
            field=models.BooleanField(default=False, editable=False, verbose_name='Avance aplicado'),
        ),
        migrations.AddField(
            model_name='actividad',
            name='aplicado_en',
            field=models.DateTimeField(blank=True, editable=False, null=True, verbose_name='Avance aplicado el'),
        ),
    ]
