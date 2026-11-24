from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from gestion_institucional.models import Delegacion
from gestorPeriodosApp.models import InstanciaProgramacion, ProgramacionPeriodo
from gestorPeriodosApp.services import iniciar_programacion


class Command(BaseCommand):
	help = (
		'Previsualiza o activa todas las delegaciones de una instancia programada '
		'que quedó pendiente.'
	)

	def add_arguments(self, parser):
		parser.add_argument('--periodo-id', type=int, required=True)
		parser.add_argument('--instancia', type=int, required=True, help='Número de instancia.')
		parser.add_argument(
			'--delegaciones-esperadas',
			type=int,
			required=True,
			help='Cantidad exacta de delegaciones que deben cubrirse.',
		)
		parser.add_argument(
			'--apply',
			action='store_true',
			help='Activa las programaciones; sin esta opción solo muestra una vista previa.',
		)

	def handle(self, *args, **options):
		periodo_id = options['periodo_id']
		numero_instancia = options['instancia']
		delegaciones_esperadas = options['delegaciones_esperadas']

		if delegaciones_esperadas < 1:
			raise CommandError('--delegaciones-esperadas debe ser mayor que cero.')

		if options['apply']:
			with transaction.atomic():
				delegacion_ids = list(
					Delegacion.objects.select_for_update()
					.order_by('pk')
					.values_list('pk', flat=True)
				)
				programaciones = list(
					ProgramacionPeriodo.objects.select_for_update()
					.filter(delegacion_id__in=delegacion_ids)
					.select_related('periodo', 'instancia', 'delegacion')
					.order_by('delegacion_id', 'fecha_inicio', 'pk')
				)
				seleccionadas = self._seleccionar(
					programaciones, periodo_id, numero_instancia,
				)
				self._validar(seleccionadas, delegacion_ids, delegaciones_esperadas)
				self._reportar(seleccionadas, periodo_id, numero_instancia)

				if all(
					programacion.estado == ProgramacionPeriodo.ESTADO_ACTIVO
					for programacion in seleccionadas
				):
					self.stdout.write(self.style.SUCCESS(
						'La instancia ya estaba activa; no se realizaron cambios.'
					))
					return

				try:
					for programacion in seleccionadas:
						iniciar_programacion(
							programacion,
							fecha=programacion.fecha_inicio,
						)
				except ValidationError as error:
					raise CommandError(
						f'No se pudo completar la activación; no se aplicaron cambios: {error}'
					) from error

			self.stdout.write(self.style.SUCCESS(
				f'Se activaron {len(seleccionadas)} programaciones. '
				'El inicio efectivo corresponde a la fecha programada.'
			))
			return

		seleccionadas = list(
			ProgramacionPeriodo.objects.filter(
				periodo_id=periodo_id,
				instancia__numero=numero_instancia,
			).select_related('periodo', 'instancia', 'delegacion')
			.order_by('delegacion__nombre', 'pk')
		)
		delegacion_ids = list(Delegacion.objects.order_by('pk').values_list('pk', flat=True))
		self._validar(seleccionadas, delegacion_ids, delegaciones_esperadas)
		self._reportar(seleccionadas, periodo_id, numero_instancia)
		self.stdout.write(self.style.WARNING(
			'Vista previa; no se realizaron cambios. Usa --apply para activar.'
		))

	def _seleccionar(self, programaciones, periodo_id, numero_instancia):
		seleccionadas = [
			programacion for programacion in programaciones
			if (
				programacion.periodo_id == periodo_id
				and programacion.instancia.numero == numero_instancia
			)
		]
		if not seleccionadas:
			raise CommandError(
				f'No existe la instancia {numero_instancia} del período ID {periodo_id}.'
			)
		return seleccionadas

	def _validar(self, programaciones, delegacion_ids, delegaciones_esperadas):
		if not programaciones:
			raise CommandError('No se encontraron programaciones para la instancia solicitada.')

		primera = programaciones[0]
		identificador = (
			f'«{primera.periodo.nombre}», instancia {primera.instancia.numero}'
		)
		delegaciones_encontradas = {
			programacion.delegacion_id for programacion in programaciones
		}
		if (
			len(programaciones) != delegaciones_esperadas
			or len(delegaciones_encontradas) != delegaciones_esperadas
			or delegaciones_encontradas != set(delegacion_ids)
			or set(primera.periodo.delegaciones.values_list('pk', flat=True))
			!= set(delegacion_ids)
		):
			raise CommandError(
				f'{identificador}: se esperaban {delegaciones_esperadas} programaciones, '
				'una por cada delegación registrada e incluida en el período; '
				f'se encontraron {len(programaciones)}. '
				'No se realizaron cambios.'
			)

		inicios = {programacion.fecha_inicio for programacion in programaciones}
		terminos = {programacion.fecha_fin for programacion in programaciones}
		if len(inicios) != 1 or len(terminos) != 1:
			raise CommandError(
				f'{identificador}: las fechas no coinciden entre delegaciones. '
				'No se realizaron cambios.'
			)
		if primera.fecha_fin < primera.fecha_inicio:
			raise CommandError(
				f'{identificador}: el término programado es anterior al inicio. '
				'No se realizaron cambios.'
			)

		estados = {programacion.estado for programacion in programaciones}
		if estados == {ProgramacionPeriodo.ESTADO_ACTIVO}:
			if any(
				programacion.inicio_real != programacion.fecha_inicio
				for programacion in programaciones
			):
				raise CommandError(
					f'{identificador}: la instancia activa tiene inicios efectivos distintos '
					'a la fecha programada. Revisión manual requerida.'
				)
			return
		if estados != {ProgramacionPeriodo.ESTADO_PROGRAMADO}:
			raise CommandError(
				f'{identificador}: se esperaba que todas las programaciones estuvieran '
				'Programadas o todas Activas. No se realizaron cambios.'
			)

		hoy = timezone.localdate()
		fecha_inicio = primera.fecha_inicio
		if fecha_inicio > hoy:
			raise CommandError(
				f'{identificador}: la fecha programada {fecha_inicio} aún no ha llegado. '
				'No se realizaron cambios.'
			)

		delegacion_ids_set = set(delegaciones_encontradas)
		otras_abiertas = [
			programacion for programacion in ProgramacionPeriodo.objects.filter(
				delegacion_id__in=delegacion_ids_set,
				estado__in=(
					ProgramacionPeriodo.ESTADO_PROGRAMADO,
					ProgramacionPeriodo.ESTADO_ACTIVO,
				),
			).exclude(instancia_id=primera.instancia_id)
		]
		for programacion in otras_abiertas:
			if programacion.estado == ProgramacionPeriodo.ESTADO_ACTIVO:
				raise CommandError(
					f'{identificador}: la delegación {programacion.delegacion_id} tiene '
					f'otra programación activa (ID {programacion.pk}). '
					'No se realizaron cambios.'
				)
			if programacion.fecha_inicio < fecha_inicio:
				raise CommandError(
					f'{identificador}: la delegación {programacion.delegacion_id} tiene '
					f'una programación anterior pendiente (ID {programacion.pk}). '
					'No se realizaron cambios.'
				)
			if (
				programacion.fecha_inicio <= primera.fecha_fin
				and programacion.fecha_fin >= fecha_inicio
			):
				raise CommandError(
					f'{identificador}: existe un rango superpuesto en la delegación '
					f'{programacion.delegacion_id} (programación ID {programacion.pk}). '
					'No se realizaron cambios.'
				)

	def _reportar(self, programaciones, periodo_id, numero_instancia):
		primera = programaciones[0]
		self.stdout.write(
			f'Período ID {periodo_id}: {primera.periodo.nombre} · '
			f'instancia {numero_instancia}.'
		)
		self.stdout.write(
			f'Programaciones seleccionadas: {len(programaciones)} · '
			f'{primera.fecha_inicio}–{primera.fecha_fin}.'
		)
		for programacion in programaciones:
			self.stdout.write(
				f'  ID {programacion.pk}: {programacion.delegacion.nombre} · '
				f'{programacion.estado}'
			)
		self.stdout.write('No se modificarán otras instancias ni períodos base.')
		self.stdout.write(
			'La transición puede traspasar ítems pendientes y actividades no resueltas '
			'del período cerrado anterior, según las reglas habituales.'
		)
