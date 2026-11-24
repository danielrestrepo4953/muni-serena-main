from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ficha_desempeno.models import ItemDesempeno
from ficha_desempeno.services import calcular_ponderadores_normalizados


def grupos_ponderaciones_activas():
	claves = ItemDesempeno.objects.filter(estado=True).values(
		'programacion_id', 'funcionario_id', 'item_meta__periodo_id',
	).order_by(
		'programacion_id', 'funcionario_id', 'item_meta__periodo_id',
	).distinct()
	for clave in claves:
		if clave['programacion_id'] is not None:
			filtro = {
				'programacion_id': clave['programacion_id'],
				'funcionario_id': clave['funcionario_id'],
				'estado': True,
			}
			identificador = f"programación {clave['programacion_id']}"
		elif clave['item_meta__periodo_id'] is not None:
			filtro = {
				'programacion__isnull': True,
				'item_meta__periodo_id': clave['item_meta__periodo_id'],
				'funcionario_id': clave['funcionario_id'],
				'estado': True,
			}
			identificador = f"período legacy {clave['item_meta__periodo_id']}"
		else:
			continue
		items = ItemDesempeno.objects.filter(**filtro).order_by('pk')
		yield f"funcionario {clave['funcionario_id']}, {identificador}", list(items)


class Command(BaseCommand):
	help = (
		'Normaliza a 100% los ponderadores activos por funcionario y período. '
		'Por defecto solo muestra una vista previa.'
	)

	def add_arguments(self, parser):
		parser.add_argument(
			'--apply',
			action='store_true',
			help='Persiste los valores normalizados; sin esta opción solo muestra una vista previa.',
		)

	def handle(self, *args, **options):
		planes = []
		invalidos = []
		for identificador, items in grupos_ponderaciones_activas():
			try:
				normalizados = calcular_ponderadores_normalizados(items)
			except ValidationError as error:
				invalidos.append(f'{identificador}: {error.messages[0]}')
				continue
			cambios = [
				item for item in items
				if item.ponderador != normalizados[item.pk]
			]
			if cambios:
				for item in cambios:
					item.ponderador = normalizados[item.pk]
				planes.extend(cambios)

		if invalidos:
			self.stderr.write(self.style.ERROR(
				'No se aplicaron cambios: hay grupos sin ponderación proporcional válida.'
			))
			for problema in invalidos[:20]:
				self.stderr.write(problema)
			if len(invalidos) > 20:
				self.stderr.write(f'... y {len(invalidos) - 20} grupos inválidos más.')
			raise CommandError('Corrige los grupos inválidos antes de aplicar la normalización.')

		if not options['apply']:
			self.stdout.write(
				f'Vista previa: {len(planes)} ponderadores cambiarían. No se modificó la base de datos.'
			)
			return

		with transaction.atomic():
			if planes:
				ItemDesempeno.objects.bulk_update(planes, ['ponderador'])
		self.stdout.write(self.style.SUCCESS(
			f'Normalización aplicada: {len(planes)} ponderadores actualizados.'
		))