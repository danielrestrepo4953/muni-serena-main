from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('agenda_colectiva', '0011_alter_compromiso_tipo_tubo'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='compromiso',
            name='actividad',
        ),
    ]
