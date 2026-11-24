from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('ActividadesApp', '0005_alter_actividad_item'),
        ('agenda_colectiva', '0012_remove_compromiso_actividad'),
    ]

    operations = [
        migrations.AddField(
            model_name='compromiso',
            name='actividad_origen',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='compromisos_origen',
                to='ActividadesApp.actividad',
                verbose_name='Actividad de origen',
            ),
        ),
    ]
