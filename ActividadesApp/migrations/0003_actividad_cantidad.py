from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('ActividadesApp', '0002_actividad_avance_aplicado'),
    ]

    operations = [
        migrations.AddField(
            model_name='actividad',
            name='cantidad',
            field=models.PositiveIntegerField(default=1, verbose_name='Cantidad'),
        ),
    ]
