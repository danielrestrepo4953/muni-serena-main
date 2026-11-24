from django.db import migrations
from django.utils import timezone


def crear_programaciones_existentes(apps, schema_editor):
	Periodo = apps.get_model('configurarMetasApp', 'Periodo')
	ProgramacionPeriodo = apps.get_model('gestorPeriodosApp', 'ProgramacionPeriodo')
	db_alias = schema_editor.connection.alias
	hoy = timezone.localdate()
	ordenes = {}

	for periodo in Periodo.objects.using(db_alias).all().order_by('fecha_inicio', 'pk'):
		if not periodo.fecha_inicio or not periodo.fecha_fin:
			continue
		for delegacion in periodo.delegaciones.using(db_alias).all():
			if ProgramacionPeriodo.objects.using(db_alias).filter(
				periodo_id=periodo.pk,
				delegacion_id=delegacion.pk,
			).exists():
				continue
			clave = delegacion.pk
			orden = ordenes.get(clave, 0)
			ordenes[clave] = orden + 1
			if periodo.estado == 'Cerrado' or periodo.fecha_fin < hoy:
				estado = 'Cerrado'
				cierre_real = periodo.fecha_cierre or periodo.fecha_fin
				inicio_real = None
			elif periodo.estado == 'Activo' and periodo.fecha_inicio <= hoy <= periodo.fecha_fin:
				estado = 'Activo'
				inicio_real = periodo.fecha_inicio
				cierre_real = None
			else:
				estado = 'Programado'
				inicio_real = None
				cierre_real = None
			ProgramacionPeriodo.objects.using(db_alias).create(
				periodo_id=periodo.pk,
				delegacion_id=delegacion.pk,
				fecha_inicio=periodo.fecha_inicio,
				fecha_fin=periodo.fecha_fin,
				orden=orden,
				estado=estado,
				inicio_real=inicio_real,
				cierre_real=cierre_real,
			)


class Migration(migrations.Migration):
	dependencies = [
		('gestorPeriodosApp', '0001_initial'),
		('configurarMetasApp', '0008_periodo_delegaciones'),
	]

	operations = [
		migrations.RunPython(crear_programaciones_existentes, migrations.RunPython.noop),
	]