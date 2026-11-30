import json
import os
from decimal import Decimal, ROUND_DOWN

from django.core.exceptions import ValidationError
from django.conf import settings


class FuncionariosService:
    @staticmethod
    def _get_path():
        data_dir = os.path.join(settings.BASE_DIR, 'ficha_desempeno', 'data')
        os.makedirs(data_dir, exist_ok=True)
        return os.path.join(data_dir, 'funcionarios.json')

    @classmethod
    def get_all(cls):
        path = cls._get_path()
        if not os.path.exists(path):
            return []
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)

    @classmethod
    def get_by_id(cls, fid):
        funcionarios = cls.get_all()
        for f in funcionarios:
            if f['id'] == int(fid):
                return f
        return None

    @classmethod
    def registrar_avance(cls, fid, cantidad):
        funcionarios = cls.get_all()
        for f in funcionarios:
            if f['id'] == int(fid):
                f['avance_actual'] += int(cantidad)
                # Incrementar el primer item de medición por defecto en este prototipo funcional
                if f['items']:
                    f['items'][0]['avance'] += int(cantidad)
                break

        with open(cls._get_path(), 'w', encoding='utf-8') as file:
            json.dump(funcionarios, file, indent=2, ensure_ascii=False)


from django.db import transaction
from django.db.models import Q

from configurarMetasApp.models import Periodo
from .models import (
    AjusteDesempenoSnapshot,
    CompromisoDesempenoSnapshot,
    EvidenciaDesempenoSnapshot,
    Funcionario,
    ItemDesempeno,
    ItemDesempenoSnapshot,
    Reconocimiento,
    RendimientoPeriodoSnapshot,
    SemaforoAjuste,
)


def reconocimientos_con_efecto_en_puntaje(reconocimientos, periodo):
    limites = {
        Reconocimiento.TIPO_FELICITACION: periodo.limite_felicitaciones,
        Reconocimiento.TIPO_PENALIZACION: periodo.limite_penalizaciones,
    }
    usados = dict.fromkeys(limites, 0)
    aplicados = []
    for ajuste in sorted(reconocimientos, key=lambda ajuste: (ajuste.fecha, ajuste.pk)):
        if ajuste.revertido_en is not None:
            continue
        limite = limites.get(ajuste.tipo)
        if limite is not None and usados[ajuste.tipo] >= limite:
            continue
        if ajuste.tipo in usados:
            usados[ajuste.tipo] += 1
        aplicados.append(ajuste)
    return aplicados


def calcular_ponderadores_normalizados(items):
    """Devuelve pesos proporcionales con dos decimales y suma exacta de 100%."""
    items = list(items)
    if not items:
        return {}
    pesos = {item.pk: Decimal(item.ponderador or 0) for item in items}
    if any(peso < 0 for peso in pesos.values()):
        raise ValidationError('No se pueden normalizar ponderadores negativos.')
    total = sum(pesos.values(), Decimal('0'))
    if total <= 0:
        raise ValidationError('Los ponderadores deben sumar más que cero para normalizarlos.')

    escala = Decimal('0.01')
    resultado = {
        item.pk: (pesos[item.pk] * Decimal('100') / total).quantize(
            escala,
            rounding=ROUND_DOWN,
        )
        for item in items
    }
    centesimas_restantes = int(
        (Decimal('100.00') - sum(resultado.values(), Decimal('0'))) * 100
    )
    orden_residuo = sorted(
        items,
        key=lambda item: (
            -(
                pesos[item.pk] * Decimal('100') / total
                - resultado[item.pk]
            ),
            item.pk,
        ),
    )
    for item in orden_residuo[:centesimas_restantes]:
        resultado[item.pk] += escala
    return resultado


def guardar_ponderadores_normalizados(items):
    """Persiste la proporción de un conjunto sin modificar sus metas de origen."""
    items = list(items)
    if not items:
        return 0
    normalizados = calcular_ponderadores_normalizados(items)
    modificados = []
    for item in items:
        valor = normalizados[item.pk]
        if item.ponderador != valor:
            item.ponderador = valor
            modificados.append(item)
    if modificados:
        ItemDesempeno.objects.bulk_update(modificados, ['ponderador'])
    return len(modificados)


def normalizar_ponderadores_programacion(programacion, funcionario_id=None):
    items = ItemDesempeno.objects.filter(programacion=programacion, estado=True)
    if funcionario_id is not None:
        return guardar_ponderadores_normalizados(items.filter(funcionario_id=funcionario_id))
    funcionarios_ids = items.values_list('funcionario_id', flat=True).distinct()
    return sum(
        guardar_ponderadores_normalizados(items.filter(funcionario_id=pk))
        for pk in funcionarios_ids
    )


def normalizar_ponderadores_periodo(periodo, funcionario_id=None):
    items = ItemDesempeno.objects.filter(
        item_meta__periodo=periodo,
        programacion__isnull=True,
        estado=True,
    )
    if funcionario_id is not None:
        return guardar_ponderadores_normalizados(items.filter(funcionario_id=funcionario_id))
    funcionarios_ids = items.values_list('funcionario_id', flat=True).distinct()
    return sum(
        guardar_ponderadores_normalizados(items.filter(funcionario_id=pk))
        for pk in funcionarios_ids
    )


def crear_snapshots_cierre(programacion, fecha_cierre):
    """Congela el resultado y sus componentes al cerrar una programación."""
    from agenda_colectiva.models import Compromiso
    from configurarMetasApp.services import color_semaforo
    from evidenciasApp.models import Evidencia
    from gestorPeriodosApp.models import ProgramacionPeriodo

    programacion = ProgramacionPeriodo.objects.select_related(
        'periodo', 'delegacion',
    ).get(pk=programacion.pk)
    fecha_inicio = programacion.inicio_real or programacion.fecha_inicio
    maximo = Decimal(programacion.periodo.maximo_computable)
    creados = 0

    funcionarios = Funcionario.objects.filter(
        delegacion_id=programacion.delegacion_id,
    ).select_related('cargo_ref')
    for funcionario in funcionarios:
        if RendimientoPeriodoSnapshot.objects.filter(
            programacion=programacion,
            funcionario=funcionario,
        ).exists():
            continue

        items = list(ItemDesempeno.objects.filter(
            programacion=programacion,
            funcionario=funcionario,
        ).order_by('pk'))
        items_activos = [item for item in items if item.estado]
        total_ponderador = sum(
            (Decimal(item.ponderador or 0) for item in items_activos),
            Decimal('0'),
        )
        reconocimientos = list(Reconocimiento.objects.filter(
            funcionario=funcionario,
            revertido_en__isnull=True,
        ).filter(
            Q(programacion=programacion)
            | Q(programacion__isnull=True, periodo=programacion.periodo)
            | Q(periodo__isnull=True, fecha__range=(fecha_inicio, fecha_cierre)),
        ).order_by('fecha', 'pk'))

        aporte_items = Decimal('0')
        aportes_por_item = {}
        cumplimientos_por_item = {}
        for item in items:
            meta = Decimal(item.meta or 0)
            avance = Decimal(item.avance or 0)
            porcentaje = avance * Decimal('100') / meta if meta > 0 else Decimal('0')
            ponderador = Decimal(item.ponderador or 0)
            aporte = (
                porcentaje * ponderador / total_ponderador
                if item.estado and total_ponderador > 0 else Decimal('0')
            )
            cumplimientos_por_item[item.pk] = porcentaje
            aportes_por_item[item.pk] = aporte
            aporte_items += aporte

        aplicados = reconocimientos_con_efecto_en_puntaje(reconocimientos, programacion.periodo)
        aplicados_ids = {ajuste.pk for ajuste in aplicados}
        ajustes_total = sum(
            (Decimal(reconocimiento.valor or 0) for reconocimiento in aplicados),
            Decimal('0'),
        )
        sin_tope = aporte_items + ajustes_total
        cumplimiento_total = min(max(sin_tope, Decimal('0')), maximo)

        snapshot = RendimientoPeriodoSnapshot.objects.create(
            programacion=programacion,
            funcionario=funcionario,
            funcionario_nombre=funcionario.nombre,
            funcionario_cargo=(funcionario.cargo_ref.nombre if funcionario.cargo_ref_id else funcionario.cargo),
            delegacion_nombre=programacion.delegacion.nombre,
            periodo_nombre=programacion.periodo.nombre,
            fecha_inicio=fecha_inicio,
            fecha_cierre=fecha_cierre,
            maximo_computable=maximo,
            cumplimiento_items=aporte_items.quantize(Decimal('0.01')),
            ajustes_total=ajustes_total.quantize(Decimal('0.01')),
            cumplimiento_total=cumplimiento_total.quantize(Decimal('0.01')),
        )
        dias_totales_base = max(1, (programacion.fecha_fin - fecha_inicio).days + 1)
        ajuste_semaforo = SemaforoAjuste.objects.filter(
            funcionario=funcionario,
            periodo=programacion.periodo,
        ).first()
        ausencias = ajuste_semaforo.total_ausencias if ajuste_semaforo else 0
        dias_totales = max(1, dias_totales_base - ausencias)
        dias_transcurridos = min(
            max(0, (fecha_cierre - fecha_inicio).days + 1),
            dias_totales,
        )
        esperado = (
            (Decimal(dias_transcurridos) * Decimal('100') / Decimal(dias_totales))
            .quantize(Decimal('0.01'))
        )
        semaforo_color, semaforo_estado = color_semaforo(
            float(cumplimiento_total),
            programacion.periodo,
            esperado_hoy=float(esperado),
        )
        snapshot.semaforo_esperado = esperado
        snapshot.semaforo_estado = semaforo_estado
        snapshot.semaforo_color = semaforo_color
        snapshot.save(update_fields=['semaforo_esperado', 'semaforo_estado', 'semaforo_color'])
        ItemDesempenoSnapshot.objects.bulk_create([
            ItemDesempenoSnapshot(
                snapshot=snapshot,
                item_origen=item,
                nombre=item.nombre,
                meta=item.meta,
                avance=item.avance,
                ponderador=item.ponderador,
                activo=item.estado,
                porcentaje_cumplimiento=cumplimientos_por_item[item.pk].quantize(Decimal('0.01')),
                resultado_ponderado=aportes_por_item[item.pk].quantize(Decimal('0.01')),
            )
            for item in items
        ])
        AjusteDesempenoSnapshot.objects.bulk_create([
            AjusteDesempenoSnapshot(
                snapshot=snapshot,
                reconocimiento_origen=reconocimiento,
                tipo=reconocimiento.tipo,
                valor=reconocimiento.valor,
                afecta_puntaje=reconocimiento.pk in aplicados_ids,
                motivo=reconocimiento.motivo,
                efecto=reconocimiento.efecto,
                fecha=reconocimiento.fecha,
            )
            for reconocimiento in reconocimientos
        ])
        if funcionario.cuenta_id is not None:
            CompromisoDesempenoSnapshot.objects.bulk_create([
                CompromisoDesempenoSnapshot(
                    snapshot=snapshot,
                    compromiso_id_origen=compromiso.pk,
                    vecino=compromiso.vecino,
                    descripcion=compromiso.descripcion,
                    estado=compromiso.estado,
                    fecha_compromiso=compromiso.fecha_compromiso,
                )
                for compromiso in Compromiso.objects.filter(
                    responsable_id=funcionario.cuenta_id,
                    territorio_id=programacion.delegacion_id,
                    creado_en__date__lte=fecha_cierre,
                ).filter(
                    Q(programacion=programacion) | Q(programacion__isnull=True),
                ).order_by('fecha_compromiso', 'pk')
            ])
            EvidenciaDesempenoSnapshot.objects.bulk_create([
                EvidenciaDesempenoSnapshot(
                    snapshot=snapshot,
                    evidencia_id_origen=evidencia.pk,
                    codigo=evidencia.codigo,
                    titulo=evidencia.titulo,
                    estado=evidencia.estado,
                    fecha=evidencia.fecha,
                    item_nombre=evidencia.item_meta.nombre,
                )
                for evidencia in Evidencia.objects.filter(
                    subido_por_id=funcionario.cuenta_id,
                    delegacion_id=programacion.delegacion_id,
                    item_meta__periodo_id=programacion.periodo_id,
                    fecha__lte=fecha_cierre,
                ).select_related('item_meta').order_by('-fecha', 'pk')
            ])
        snapshot.detalle_operativo_congelado = True
        snapshot.save(update_fields=['detalle_operativo_congelado'])
        creados += 1
    return creados


@transaction.atomic
def sincronizar_items_del_periodo(
    periodo, delegaciones_anteriores=None, funcionarios_ids=None,
):
    """Alinea los ítems de las fichas con los ítems y roles vigentes del período."""
    from gestorPeriodosApp.models import ProgramacionPeriodo
    from gestorPeriodosApp.services import _items_del_periodo_para_roles, sincronizar_items_programacion

    if ProgramacionPeriodo.objects.filter(periodo=periodo).exists():
        return sum(
            sincronizar_items_programacion(programacion)
            for programacion in ProgramacionPeriodo.objects.filter(
                periodo=periodo,
                estado=ProgramacionPeriodo.ESTADO_ACTIVO,
            )
        )

    from rolCRUDApp.models import UserRole

    from gestion_institucional.models import Delegacion

    delegaciones_actuales = set(Delegacion.objects.values_list('pk', flat=True))
    delegaciones_afectadas = delegaciones_actuales | set(delegaciones_anteriores or ())
    if not delegaciones_afectadas:
        return 0

    creados = 0
    funcionarios = Funcionario.objects.select_related('cuenta')
    if funcionarios_ids is not None:
        funcionarios = funcionarios.filter(pk__in=funcionarios_ids)
    else:
        funcionarios = funcionarios.filter(delegacion_id__in=delegaciones_afectadas)
    for funcionario in funcionarios:
        items_periodo = {}
        if (
            periodo.estado == periodo.ESTADO_ACTIVO
            and funcionario.delegacion_id in delegaciones_actuales
            and funcionario.cuenta_id
        ):
            roles_ids = set(UserRole.objects.filter(
                user=funcionario.cuenta, rol__estado=True,
            ).values_list('rol_id', flat=True))
            items_periodo = {
                item.pk: item for item in _items_del_periodo_para_roles(
                    periodo, roles_ids, funcionario.delegacion_id,
                )
            }
        existentes = {
            item.item_meta_id: item
            for item in ItemDesempeno.objects.filter(
                funcionario=funcionario, item_meta__periodo=periodo,
            )
        }
        for item_id, item in items_periodo.items():
            desempeno = existentes.get(item_id)
            if desempeno is None:
                ItemDesempeno.objects.create(
                    funcionario=funcionario,
                    item_meta=item,
                    nombre=item.nombre,
                    meta=item.meta,
                    ponderador=item.ponderacion,
                    estado=True,
                )
                creados += 1
                continue
            cambios = {}
            for campo, valor in {
                'nombre': item.nombre,
                'meta': item.meta,
                'ponderador': item.ponderacion,
                'estado': True,
            }.items():
                if getattr(desempeno, campo) != valor:
                    setattr(desempeno, campo, valor)
                    cambios[campo] = valor
            if cambios:
                desempeno.save(update_fields=list(cambios))

        for item_id, desempeno in existentes.items():
            if item_id not in items_periodo and desempeno.estado:
                desempeno.estado = False
                desempeno.save(update_fields=['estado'])
        if periodo.estado == Periodo.ESTADO_ACTIVO:
            normalizar_ponderadores_periodo(periodo, funcionario_id=funcionario.pk)
    return creados


@transaction.atomic
def sincronizar_items_de_funcionario(funcionario, delegacion_anterior=None):
    """Recalcular las asignaciones del funcionario tras cambiar rol o delegación."""
    from gestorPeriodosApp.models import ProgramacionPeriodo
    from gestorPeriodosApp.services import sincronizar_items_programacion

    delegaciones = {funcionario.delegacion_id, delegacion_anterior} - {None}
    programaciones_activas = ProgramacionPeriodo.objects.filter(
        delegacion_id__in=delegaciones,
        estado=ProgramacionPeriodo.ESTADO_ACTIVO,
    )
    for programacion in programaciones_activas:
        sincronizar_items_programacion(programacion, funcionario_id=funcionario.pk)

    periodos = Periodo.objects.filter(
        Q(items__items_desempeno__funcionario=funcionario)
        | Q(estado=Periodo.ESTADO_ACTIVO)
    ).distinct()
    for periodo in periodos:
        if ProgramacionPeriodo.objects.filter(periodo=periodo).exists():
            continue
        sincronizar_items_del_periodo(
            periodo,
            delegaciones_anteriores={delegacion_anterior} - {None},
            funcionarios_ids={funcionario.pk},
        )


def asignar_items_del_periodo(periodo):
    """Compatibilidad con llamadas existentes al activar un período."""
    return sincronizar_items_del_periodo(periodo)
