from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('ficha_desempeno', '0015_itemdesempeno_estado'),
    ]

    operations = [
        migrations.AlterField(
            model_name='itemdesempeno',
            name='meta',
            field=models.DecimalField(default=0, decimal_places=2, max_digits=12, verbose_name='Meta'),
        ),
    ]