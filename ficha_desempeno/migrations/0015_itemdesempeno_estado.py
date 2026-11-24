from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('ficha_desempeno', '0014_delete_actividad'),
    ]

    operations = [
        migrations.AddField(
            model_name='itemdesempeno',
            name='estado',
            field=models.BooleanField(default=True, verbose_name='Activo en el período'),
        ),
    ]