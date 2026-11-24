from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from configurarMetasApp.models import Periodo
from gestorPeriodosApp.models import ProgramacionPeriodo
from gestorPeriodosApp.services import cancelar_programacion, cerrar_programacion


class Command(BaseCommand):
	help = (
		'Previsualiza o finaliza todas las programaciones activas y cancela las futuras. '
		'Los períodos base sin programación solo se informan.'
	)

	def add_arguments(self, parser):
		parser.add_argument(
			'--apply',
			action='store_true',
			help='Aplica los cierres y cancelaciones; sin esta opción solo muestra una vista previa.',
		)

	def handle(self, *args, **options):
		hoy = timezone.localdate()
		consulta = ProgramacionPeriodo.objects.filter(
			estado__in=(
				ProgramacionPeriodo.ESTADO_ACTIVO,
				ProgramacionPeriodo.ESTADO_PROGRAMADO,
			),
		).select_related('periodo', 'delegacion').order_by('delegacion__nombre', 'fecha_inicio')
		if options['apply']:
			with transaction.atomic():
				programaciones = list(consulta.select_for_update())
				self._reportar(hoy, programaciones)
				self._aplicar(programaciones, hoy)
			return

		programaciones = list(consulta)
		self._reportar(hoy, programaciones)
		self.stdout.write(self.style.WARNING('Vista previa; no se realizaron cambios. Usa --apply para ejecutar.'))

	def _reportar(self, hoy, programaciones):
		activas = [
			programacion for programacion in programaciones
			if programacion.estado == ProgramacionPeriodo.ESTADO_ACTIVO
		]
		futuras = [
			programacion for programacion in programaciones
			if programacion.estado == ProgramacionPeriodo.ESTADO_PROGRAMADO
		]
		sin_programacion = list(
			Periodo.objects.filter(
				estado=Periodo.ESTADO_ACTIVO,
				programaciones__isnull=True,
			).order_by('nombre').values_list('nombre', flat=True)
		)

		self.stdout.write(f'Fecha local de ejecución: {hoy}.')
		self.stdout.write(f'Programaciones activas que se cerrarían: {len(activas)}.')
		for programacion in activas:
			self.stdout.write(
				f'  Cerrar: {programacion.periodo.nombre} · {programacion.delegacion.nombre}'
			)
		self.stdout.write(f'Programaciones futuras que se cancelarían: {len(futuras)}.')
		for programacion in futuras:
			self.stdout.write(
				f'  Cancelar: {programacion.periodo.nombre} · {programacion.delegacion.nombre}'
			)
		self.stdout.write(
			f'Períodos base activos sin programación que no se modificarían: {len(sin_programacion)}.'
		)
		for nombre in sin_programacion:
			self.stdout.write(f'  Sin cambios: {nombre}')

	def _aplicar(self, programaciones, hoy):
		activas = [
			programacion for programacion in programaciones
			if programacion.estado == ProgramacionPeriodo.ESTADO_ACTIVO
		]
		futuras = [
			programacion for programacion in programaciones
			if programacion.estado == ProgramacionPeriodo.ESTADO_PROGRAMADO
		]
		cerradas = 0
		canceladas = 0
		for programacion in activas:
			cerradas += bool(cerrar_programacion(programacion, fecha=hoy))
		for programacion in futuras:
			canceladas += bool(cancelar_programacion(programacion))

		self.stdout.write(self.style.SUCCESS(
			f'Proceso aplicado: {cerradas} programaciones cerradas y {canceladas} canceladas.'
		))
