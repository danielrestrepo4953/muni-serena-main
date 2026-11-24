import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def agrupar_programaciones_existentes(apps, schema_editor):
	alias = schema_editor.connection.alias
	InstanciaProgramacion = apps.get_model('gestorPeriodosApp', 'InstanciaProgramacion')
	ProgramacionPeriodo = apps.get_model('gestorPeriodosApp', 'ProgramacionPeriodo')

	periodo_ids = list(
		ProgramacionPeriodo.objects.using(alias)
		.order_by()
		.values_list('periodo_id', flat=True)
		.distinct()
	)
	for periodo_id in periodo_ids:
		primera = ProgramacionPeriodo.objects.using(alias).filter(
			periodo_id=periodo_id,
		).order_by('pk').values('creado_por_id').first()
		instancia = InstanciaProgramacion.objects.using(alias).create(
			periodo_id=periodo_id,
			numero=1,
			creado_por_id=primera['creado_por_id'],
		)
		ProgramacionPeriodo.objects.using(alias).filter(
			periodo_id=periodo_id,
		).update(instancia_id=instancia.pk)


class Migration(migrations.Migration):

	dependencies = [
		('gestorPeriodosApp', '0003_programacionperiodo_cancelado'),
		migrations.swappable_dependency(settings.AUTH_USER_MODEL),
	]

	operations = [
		migrations.CreateModel(
			name='InstanciaProgramacion',
			fields=[
				(
					'id',
					models.BigAutoField(
						auto_created=True,
						primary_key=True,
						serialize=False,
						verbose_name='ID',
					),
				),
				('numero', models.PositiveIntegerField(verbose_name='Número de instancia')),
				('creado_en', models.DateTimeField(auto_now_add=True, verbose_name='Creado el')),
				(
					'creado_por',
					models.ForeignKey(
						blank=True,
						null=True,
						on_delete=django.db.models.deletion.SET_NULL,
						related_name='instancias_programacion_creadas',
						to=settings.AUTH_USER_MODEL,
						verbose_name='Programado por',
					),
				),
				(
					'periodo',
					models.ForeignKey(
						on_delete=django.db.models.deletion.PROTECT,
						related_name='instancias_programacion',
						to='configurarMetasApp.periodo',
						verbose_name='Plantilla de período',
					),
				),
			],
			options={
				'verbose_name': 'Instancia de programación global',
				'verbose_name_plural': 'Instancias de programación global',
				'ordering': ['periodo_id', 'numero', 'pk'],
				'constraints': [
					models.UniqueConstraint(
						fields=('periodo', 'numero'),
						name='instancia_programacion_periodo_numero_unq',
					),
				],
			},
		),
		migrations.AddField(
			model_name='programacionperiodo',
			name='instancia',
			field=models.ForeignKey(
				blank=True,
				null=True,
				on_delete=django.db.models.deletion.PROTECT,
				related_name='programaciones',
				to='gestorPeriodosApp.instanciaprogramacion',
				verbose_name='Instancia de programación',
			),
		),
		migrations.RunPython(
			agrupar_programaciones_existentes,
			migrations.RunPython.noop,
		),
		migrations.AlterField(
			model_name='programacionperiodo',
			name='instancia',
			field=models.ForeignKey(
				on_delete=django.db.models.deletion.PROTECT,
				related_name='programaciones',
				to='gestorPeriodosApp.instanciaprogramacion',
				verbose_name='Instancia de programación',
			),
		),
		migrations.RemoveConstraint(
			model_name='programacionperiodo',
			name='programacion_periodo_delegacion_unica',
		),
		migrations.AddConstraint(
			model_name='programacionperiodo',
			constraint=models.UniqueConstraint(
				fields=('instancia', 'delegacion'),
				name='programacion_instancia_delegacion_unica',
			),
		),
		# Multiple instances cannot be represented under the previous period/delegation uniqueness.
		migrations.RunPython(migrations.RunPython.noop, reverse_code=None),
	]
