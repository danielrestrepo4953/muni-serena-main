from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('ActividadesApp', '0004_actividad_legacy_id'),
        ('ficha_desempeno', '0020_rendimientoperiodosnapshot_itemdesempenosnapshot_and_more'),
    ]

    operations = [
        migrations.AlterField(
            model_name='actividad',
            name='item',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='actividades_app',
                to='ficha_desempeno.itemdesempeno',
                verbose_name='Item de desempeno',
            ),
        ),
    ]
