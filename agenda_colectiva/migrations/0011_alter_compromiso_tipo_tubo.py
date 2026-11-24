from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('agenda_colectiva', '0010_compromiso_campos_excel'),
    ]

    operations = [
        migrations.AlterField(
            model_name='compromiso',
            name='tipo_tubo',
            field=models.CharField(
                blank=True,
                choices=[('Territorio', 'Territorio'), ('Companias', 'Compañías'),
                         ('Antena', 'Antena'), ('Cartas', 'Cartas')],
                default='Territorio', max_length=20, verbose_name='Tipo de tubo',
            ),
        ),
    ]
