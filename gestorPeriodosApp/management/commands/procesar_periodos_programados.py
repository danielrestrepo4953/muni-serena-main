from datetime import date

from django.core.management.base import BaseCommand, CommandError

from gestorPeriodosApp.services import procesar_programaciones


class Command(BaseCommand):
	help = 'Activa programaciones cuya fecha llegó y cierra las que vencieron.'

	def add_arguments(self, parser):
		parser.add_argument(
			'--fecha',
			help='Fecha de proceso ISO (AAAA-MM-DD); por defecto, hoy.',
		)

	def handle(self, *args, **options):
		fecha = options.get('fecha')
		if fecha:
			try:
				fecha = date.fromisoformat(fecha)
			except ValueError as error:
				raise CommandError('La fecha debe tener formato AAAA-MM-DD.') from error
		resultado = procesar_programaciones(hoy=fecha)
		if resultado['conflictos']:
			raise CommandError(
				'No se procesaron programaciones: se detectaron conflictos en '
				f'{resultado["conflictos"]} delegación(es). Revise los rangos superpuestos; '
				'no se aplicaron cambios.'
			)
		if resultado.get('borradores_bloqueados'):
			self.stdout.write(self.style.WARNING('Inicio bloqueado: hay una programación con ítems o ponderaciones incompletos.'))
		self.stdout.write(self.style.SUCCESS(
			f'Programaciones activadas: {resultado["activadas"]}; '
			f'cerradas: {resultado["cerradas"]}; delegaciones con conflictos: 0.'
		))