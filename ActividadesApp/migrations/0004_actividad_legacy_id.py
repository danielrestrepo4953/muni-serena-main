from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('ActividadesApp', '0003_actividad_cantidad'),
    ]

    operations = [
        migrations.AddField(
            model_name='actividad',
            name='legacy_id',
            field=models.PositiveIntegerField(
                blank=True, editable=False, null=True, unique=True,
                verbose_name='ID actividad legacy',
            ),
        ),
    ]
