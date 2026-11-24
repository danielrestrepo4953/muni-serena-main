from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('configurarMetasApp', '0005_periodo_estado_periodo_fecha_fin_and_more'),
    ]

    operations = [
        migrations.AlterField(
            model_name='periodo',
            name='maximo_computable',
            field=models.DecimalField(
                decimal_places=2,
                default=150,
                help_text='Tope de cumplimiento ponderado (la línea base académica es 150%).',
                max_digits=5,
                verbose_name='Máximo computable (%)',
            ),
        ),
    ]
