from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from ficha_desempeno.models import Reconocimiento
from gestorPeriodosApp.models import InstanciaProgramacion, ProgramacionPeriodo


class Command(BaseCommand):
	help = (
		'Previsualiza o elimina programaciones que abarcan desde una fecha indicada y sus '
		'reconocimientos asociados, sin eliminar las definiciones de períodos.'
	)

	def add_arguments(self, parser):
		parser.add_argument(
			'--desde',
			help='Fecha inicial ISO (AAAA-MM-DD); por defecto, hoy.',
		)
		parser.add_argument(
			'--apply',
			action='store_true',
			help='Elimina las programaciones y reconocimientos encontrados; sin esta opción solo muestra una vista previa.',
		)

	def handle(self, *args, **options):
		desde = timezone.localdate()
		if options['desde']:
			try:
				desde = date.fromisoformat(options['desde'])
			except ValueError as error:
				raise CommandError('La fecha debe tener formato AAAA-MM-DD.') from error

		consulta = ProgramacionPeriodo.objects.filter(
			fecha_fin__gte=desde,
		).select_related('periodo', 'delegacion').order_by(
			'delegacion__nombre', 'fecha_inicio', 'pk',
		)

		if options['apply']:
			with transaction.atomic():
				programaciones = list(consulta.select_for_update())
				instancias_ids = {programacion.instancia_id for programacion in programaciones}
				reconocimientos = list(
					Reconocimiento.objects.select_for_update()
					.filter(programacion_id__in=[programacion.pk for programacion in programaciones])
					.select_related('funcionario')
					.order_by('programacion_id', 'fecha', 'pk')
				)
				self._reportar(desde, programaciones, reconocimientos)
				Reconocimiento.objects.filter(
					pk__in=[reconocimiento.pk for reconocimiento in reconocimientos],
				).delete()
				for programacion in programaciones:
					programacion.delete()
				instancias_huerfanas, _ = InstanciaProgramacion.objects.filter(
					pk__in=instancias_ids,
					programaciones__isnull=True,
				).delete()
			self.stdout.write(self.style.SUCCESS(
				f'Se eliminaron {len(reconocimientos)} reconocimientos y '
				f'{len(programaciones)} programaciones y {instancias_huerfanas} instancias vacías. '
				'Las definiciones de períodos se conservaron.'
			))
			return

		programaciones = list(consulta)
		reconocimientos = list(
			Reconocimiento.objects.filter(
				programacion_id__in=[programacion.pk for programacion in programaciones],
			).select_related('funcionario').order_by('programacion_id', 'fecha', 'pk')
		)
		self._reportar(desde, programaciones, reconocimientos)
		self.stdout.write(self.style.WARNING(
			'Vista previa; no se realizaron cambios. Usa --apply para eliminar estas programaciones.'
		))

	def _reportar(self, desde, programaciones, reconocimientos):
		self.stdout.write(
			f'Programaciones con fecha de término igual o posterior a {desde}: {len(programaciones)}.'
		)
		for programacion in programaciones:
			self.stdout.write(
				f'  ID {programacion.pk}: {programacion.periodo.nombre} · '
				f'{programacion.delegacion.nombre} · {programacion.estado} · '
				f'{programacion.fecha_inicio}–{programacion.fecha_fin}'
			)
		self.stdout.write(
			f'Reconocimientos de prueba que se eliminarían: {len(reconocimientos)}.'
		)
		for reconocimiento in reconocimientos:
			self.stdout.write(
				f'  ID {reconocimiento.pk}: {reconocimiento.funcionario.nombre} · '
				f'{reconocimiento.tipo} · {reconocimiento.valor} · {reconocimiento.fecha} · '
				f'{reconocimiento.motivo}'
			)
		self.stdout.write('Las definiciones de períodos no se eliminarán.')
