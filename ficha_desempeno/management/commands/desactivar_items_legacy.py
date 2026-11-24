from django.core.management.base import BaseCommand
from django.db import transaction

from ficha_desempeno.models import ItemDesempeno


class Command(BaseCommand):
    help = 'Desactiva ítems de desempeño legacy que no están vinculados a un ítem de período.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--apply',
            action='store_true',
            help='Aplicar la desactivación. Sin esta opción solo muestra una vista previa.',
        )

    def handle(self, *args, **options):
        legacy = ItemDesempeno.objects.filter(item_meta__isnull=True, estado=True)
        cantidad = legacy.count()
        self.stdout.write(f'Ítems legacy activos sin período asociado: {cantidad}')

        for item in legacy.select_related('funcionario', 'funcionario__delegacion').order_by(
            'funcionario__delegacion__nombre', 'funcionario__nombre', 'nombre',
        )[:20]:
            delegacion = item.funcionario.delegacion.nombre if item.funcionario.delegacion_id else 'Sin delegación'
            self.stdout.write(
                f'  ID {item.pk} | {delegacion} | {item.funcionario.nombre} | '
                f'{item.nombre} | avance {item.avance}/{item.meta}'
            )
        if cantidad > 20:
            self.stdout.write(f'  ... y {cantidad - 20} más')

        if not options['apply']:
            self.stdout.write(self.style.WARNING('Vista previa solamente. Usa --apply para desactivar estos ítems.'))
            return

        with transaction.atomic():
            actualizados = legacy.update(estado=False)
        self.stdout.write(self.style.SUCCESS(f'Ítems desactivados: {actualizados}. Sus avances e historial se conservaron.'))
