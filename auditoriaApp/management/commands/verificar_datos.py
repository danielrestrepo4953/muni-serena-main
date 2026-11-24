"""Corrobora que las fichas y archivos estén ligados a datos reales de la BD.

Uso:
    python manage.py verificar_datos
    python manage.py verificar_datos --fix

Con --fix solo aplica correcciones seguras y reversibles:
- crea/vinculla el catálogo Cargo desde el texto de Funcionario.cargo;
- vincula ItemDesempeno.item_meta por nombre único del período vigente;
- completa Evidencia.delegacion desde la cuenta que la subió.
No inventa responsables, unidades ni fechas.
"""

from django.core.management.base import BaseCommand
from django.db.models import Count

from ActividadesApp.models import Actividad as ActividadApp
from agenda_colectiva.models import Compromiso
from catalogosApp.models import Cargo
from configurarMetasApp.models import ItemMeta, periodo_vigente
from correspondenciaApp.models import Carta
from evidenciasApp.models import Evidencia
from ficha_desempeno.models import Funcionario, ItemDesempeno


class Command(BaseCommand):
    help = 'Audita y corrige enlaces seguros entre fichas, catálogos y archivos.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--fix', action='store_true',
            help='Aplica las correcciones seguras (cargo_ref, item_meta, delegación de evidencias).',
        )

    def handle(self, *args, **options):
        fix = options['fix']
        self.stdout.write('Auditoría de integridad de datos SGR')
        self.stdout.write('=' * 52)

        self._cargos(fix)
        self._items_meta(fix)
        self._evidencias(fix)
        self._pendientes()
        self.stdout.write('=' * 52)
        self.stdout.write('Auditoría finalizada.')

    def _cargos(self, fix):
        sin_cargo = Funcionario.objects.filter(cargo_ref__isnull=True).exclude(cargo='')
        total = sin_cargo.count()
        self.stdout.write(f'Funcionarios sin cargo_ref: {total}')
        if fix and total:
            corregidos = 0
            for funcionario in sin_cargo.only('pk', 'cargo'):
                nombre = (funcionario.cargo or '').strip()
                if not nombre:
                    continue
                cargo, _ = Cargo.objects.get_or_create(nombre=nombre)
                Funcionario.objects.filter(pk=funcionario.pk).update(cargo_ref=cargo)
                corregidos += 1
            self.stdout.write(f'  cargo_ref corregidos: {corregidos}')
        self.stdout.write(
            f'Cargos en catálogo: {Cargo.objects.count()} '
            f'(activos: {Cargo.objects.filter(estado=True).count()})'
        )

    def _items_meta(self, fix):
        sin_meta = ItemDesempeno.objects.filter(item_meta__isnull=True)
        total = sin_meta.count()
        self.stdout.write(f'Ítems de desempeño sin item_meta: {total}')
        periodo = periodo_vigente()
        if fix and total and periodo is not None:
            corregidos = 0
            for item in sin_meta.select_related('funcionario'):
                metas = ItemMeta.objects.filter(
                    periodo=periodo, nombre__iexact=item.nombre.strip(),
                )
                if metas.count() == 1:
                    ItemDesempeno.objects.filter(pk=item.pk).update(item_meta=metas.first())
                    corregidos += 1
            self.stdout.write(f'  item_meta corregidos por nombre único: {corregidos}')

    def _evidencias(self, fix):
        sin_delegacion = Evidencia.objects.filter(
            delegacion__isnull=True, subido_por__isnull=False,
        ).select_related('subido_por__security_profile', 'compromiso__territorio')
        total = sin_delegacion.count()
        self.stdout.write(f'Evidencias sin delegación: {total}')
        if fix and total:
            corregidos = 0
            for evidencia in sin_delegacion:
                delegacion_id = None
                perfil = getattr(evidencia.subido_por, 'security_profile', None)
                if perfil is not None and perfil.delegacion_id:
                    delegacion_id = perfil.delegacion_id
                elif evidencia.compromiso_id and evidencia.compromiso.territorio_id:
                    delegacion_id = evidencia.compromiso.territorio_id
                else:
                    funcionario = evidencia.subido_por.funcionarios_desempeno.first()
                    if funcionario is not None and funcionario.delegacion_id:
                        delegacion_id = funcionario.delegacion_id
                if delegacion_id:
                    Evidencia.objects.filter(pk=evidencia.pk).update(delegacion_id=delegacion_id)
                    corregidos += 1
            self.stdout.write(f'  delegaciones de evidencia corregidas: {corregidos}')

    def _pendientes(self):
        self.stdout.write('Pendientes que requieren decisión humana:')
        self.stdout.write(f'  Compromisos sin responsable: {Compromiso.objects.filter(responsable__isnull=True).count()}')
        self.stdout.write(f'  Cartas sin unidad: {Carta.objects.filter(unidad__isnull=True).count()}')
        self.stdout.write(
            f'  Actividades APP con ítem sin meta: '
            f'{ActividadApp.objects.filter(item__item_meta__isnull=True).count()}'
        )
        duplicados = (
            ItemDesempeno.objects.filter(item_meta__isnull=False)
            .values('funcionario_id', 'item_meta_id')
            .annotate(total=Count('id'))
            .filter(total__gt=1)
            .count()
        )
        self.stdout.write(f'  Ítems de desempeño duplicados por meta: {duplicados}')
