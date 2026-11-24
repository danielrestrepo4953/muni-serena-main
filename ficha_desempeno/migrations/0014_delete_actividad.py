from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('agenda_colectiva', '0012_remove_compromiso_actividad'),
        ('ficha_desempeno', '0013_funcionario_cargo_ref'),
    ]

    operations = [
        migrations.DeleteModel(
            name='Actividad',
        ),
    ]
