from django.db import migrations, models


class Migration(migrations.Migration):

	dependencies = [
		('gestorPeriodosApp', '0002_seed_existing_periodos'),
	]

	operations = [
		migrations.AlterField(
			model_name='programacionperiodo',
			name='estado',
			field=models.CharField(
				choices=[
					('Programado', 'Programado'),
					('Activo', 'Activo'),
					('Cerrado', 'Cerrado'),
					('Cancelado', 'Cancelado'),
				],
				default='Programado',
				max_length=20,
				verbose_name='Estado',
			),
		),
	]
