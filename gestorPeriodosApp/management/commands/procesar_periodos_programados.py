from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from gestorPeriodosApp.services import procesar_programaciones


class Command(BaseCommand):
	help = 'Activa programaciones cuya fecha llegó y cierra las que vencieron.'

	def add_arguments(self, parser):
		parser.add_argument('--simular', action='store_true', help='Ensaya los cambios y revierte la transacción.')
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
		if options['simular']:
			with transaction.atomic():
				resultado = procesar_programaciones(hoy=fecha)
				transaction.set_rollback(True)
			self.stdout.write('Simulación: los cambios fueron revertidos.')
		else:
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
