import json
import os
from django.conf import settings


class TuboTrabajoService:
    @staticmethod
    def _get_path():
        data_dir = os.path.join(settings.BASE_DIR, 'agenda_colectiva', 'data')
        os.makedirs(data_dir, exist_ok=True)
        return os.path.join(data_dir, 'tubo_trabajo.json')

    @classmethod
    def get_all(cls):
        path = cls._get_path()
        if not os.path.exists(path):
            return []
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)

    @classmethod
    def get_by_id(cls, tid):
        compromisos = cls.get_all()
        for c in compromisos:
            if c['id'] == int(tid):
                return c
        return None

    @classmethod
    def create(cls, data):
        compromisos = cls.get_all()
        new_id = max([c['id'] for c in compromisos]) + 1 if compromisos else 1
        nuevo = {
            "id": new_id,
            "vecino": data['vecino'],
            "telefono": data['telefono'],
            "territorio": data['territorio'],
            "descripcion": data['descripcion'],
            "estado": "Ingresado",
            "fecha_compromiso": str(data['fecha_compromiso']),
            "responsable_id": int(data['responsable_id'])
        }
        compromisos.append(nuevo)
        cls._save(compromisos)
        return nuevo

    @classmethod
    def update(cls, tid, data):
        compromisos = cls.get_all()
        for c in compromisos:
            if c['id'] == int(tid):
                c['vecino'] = data['vecino']
                c['telefono'] = data['telefono']
                c['territorio'] = data['territorio']
                c['descripcion'] = data['descripcion']
                c['fecha_compromiso'] = str(data['fecha_compromiso'])
                c['responsable_id'] = int(data['responsable_id'])
                break
        cls._save(compromisos)

    @classmethod
    def update_estado(cls, tid, nuevo_estado):
        compromisos = cls.get_all()
        for c in compromisos:
            if c['id'] == int(tid):
                c['estado'] = nuevo_estado
                break
        cls._save(compromisos)

    @classmethod
    def delete(cls, tid):
        compromisos = cls.get_all()
        compromisos = [c for c in compromisos if c['id'] != int(tid)]
        cls._save(compromisos)

    @classmethod
    def _save(cls, data):
        with open(cls._get_path(), 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)


def programaciones_vigentes_compromisos():
    from django.utils import timezone
    from gestorPeriodosApp.models import ProgramacionPeriodo

    hoy = timezone.localdate()
    return ProgramacionPeriodo.objects.filter(
        estado=ProgramacionPeriodo.ESTADO_ACTIVO, delegacion__activo=True,
        inicio_real__lte=hoy, fecha_fin__gte=hoy,
    )


def filtrar_revision_vigente(queryset):
    from django.db.models import Q

    return queryset.filter(
        Q(revision_por_actividad=False) | Q(programacion__in=programaciones_vigentes_compromisos()),
    )


def items_compromiso():
    from ficha_desempeno.models import ItemDesempeno

    return ItemDesempeno.objects.filter(
        estado=True, programacion__in=programaciones_vigentes_compromisos(),
    ).select_related('funcionario', 'programacion')


def tiene_evidencia_anterior(compromiso):
    return bool(compromiso.actividad_revision_anterior_id and
                compromiso.actividad_revision_anterior.evidencias.exists())


def validar_envio_compromiso(compromiso):
    from django.core.exceptions import ValidationError

    if not compromiso.item_id or not items_compromiso().filter(
        pk=compromiso.item_id, funcionario__cuenta_id=compromiso.responsable_id,
        funcionario__delegacion_id=compromiso.territorio_id,
        programacion__delegacion_id=compromiso.territorio_id,
    ).exists():
        raise ValidationError('Asigna un ítem vigente a la ficha del responsable en la delegación del compromiso.', code='item_required')
    if compromiso.programacion_id and compromiso.item.programacion_id != compromiso.programacion_id:
        raise ValidationError('El ítem debe corresponder al período del compromiso.', code='item_required')
    if not compromiso.evidencias.exists() and not tiene_evidencia_anterior(compromiso):
        raise ValidationError('Adjunta al menos una evidencia antes de enviar el compromiso a revisión.', code='evidence_required')


def trasladar_compromisos(programacion, anterior):
    from .models import Compromiso
    from ficha_desempeno.models import ItemDesempeno
    from gestorPeriodosApp.services import normalizar_nombre_item

    pendientes = Compromiso.objects.select_for_update().filter(
        territorio_id=programacion.delegacion_id, revision_por_actividad=False,
        programacion_id__in=[anterior.pk] if anterior else [],
    )
    sin_periodo = Compromiso.objects.select_for_update().filter(
        territorio_id=programacion.delegacion_id, revision_por_actividad=False, programacion__isnull=True,
    )
    candidatos = (pendientes | sin_periodo).exclude(
        estado=Compromiso.ESTADO_REALIZADO,
        revision__in=(Compromiso.REVISION_ACEPTADA, Compromiso.REVISION_RECHAZADA),
    )
    equivalencias = {}
    for item in ItemDesempeno.objects.filter(
        programacion=programacion, estado=True, item_meta__periodo_id=programacion.periodo_id,
    ).select_related('funcionario'):
        equivalencias[(item.funcionario.cuenta_id, normalizar_nombre_item(item.nombre))] = item.pk
    for compromiso in candidatos.order_by('pk'):
        item_id = None
        if compromiso.item_id:
            item_id = equivalencias.get((compromiso.responsable_id, normalizar_nombre_item(compromiso.item.nombre)))
        Compromiso.objects.filter(pk=compromiso.pk).update(
            programacion=programacion, item_id=item_id, version=compromiso.version + 1,
        )



def delegaciones_gestion_compromiso(request):
    perfil = getattr(request.user, 'security_profile', None)
    if perfil is None:
        return set()
    return set(perfil.delegaciones_autorizadas.filter(activo=True).values_list('pk', flat=True)) or (
        {perfil.delegacion_id} if perfil.delegacion_id else set()
    )


def limitar_compromisos_por_delegacion(request, queryset):
    from loginApp.security import aplicar_filtro_delegacion
    from rolCRUDApp.decorators import user_has_role_permission

    if user_has_role_permission(request.user, 'agenda.manage_all'):
        return queryset
    if user_has_role_permission(request.user, 'agenda.manage_delegation'):
        return queryset.filter(territorio_id__in=delegaciones_gestion_compromiso(request))
    return aplicar_filtro_delegacion(request, queryset, 'territorio')


def puede_consultar_adjuntos(request, compromiso):
    from .models import Compromiso
    from rolCRUDApp.decorators import user_has_role_permission

    if not user_has_role_permission(request.user, 'agenda.view'):
        return False
    queryset = filtrar_revision_vigente(Compromiso.objects.filter(pk=compromiso.pk))
    return limitar_compromisos_por_delegacion(request, queryset).exists()


def alcance_adjuntos(user):
    from rolCRUDApp.decorators import user_has_role_permission

    puede_cargar = user_has_role_permission(user, 'evidencias.create')
    alcance_global = user_has_role_permission(user, 'agenda.manage_all')
    puede_cargar_propio = puede_cargar or user_has_role_permission(user, 'agenda.manage_delegation')
    return puede_cargar_propio, puede_cargar and alcance_global


def compromisos_para_adjuntar(request):
    from .models import Compromiso
    from rolCRUDApp.decorators import user_has_role_permission

    user = request.user
    puede_cargar, alcance_global = alcance_adjuntos(user)
    queryset = Compromiso.objects.select_related('territorio')
    if not puede_cargar:
        return queryset.none()
    if not alcance_global:
        queryset = queryset.filter(responsable=user)
    if user_has_role_permission(user, 'agenda.view'):
        queryset = filtrar_revision_vigente(limitar_compromisos_por_delegacion(request, queryset))
    return queryset


def puede_gestionar_adjuntos(user, compromiso, *, alcance=None):
    puede_cargar, alcance_global = alcance if alcance is not None else alcance_adjuntos(user)
    return compromiso.editable and (alcance_global or (
        puede_cargar and compromiso.responsable_id == user.pk
    ))


def puede_gestionar_adjuntos_en_peticion(request, compromiso):
    from rolCRUDApp.decorators import user_has_role_permission

    if not puede_gestionar_adjuntos(request.user, compromiso):
        return False
    return (not user_has_role_permission(request.user, 'agenda.view')
            or puede_consultar_adjuntos(request, compromiso))


def puede_gestionar_compromiso(request, compromiso):
    from rolCRUDApp.decorators import user_has_role_permission

    if compromiso.es_historico:
        return False
    alcance = getattr(request, '_gestion_compromisos', None)
    if alcance is None:
        alcance = (
            user_has_role_permission(request.user, 'agenda.manage_all'),
            user_has_role_permission(request.user, 'agenda.manage_delegation'),
            user_has_role_permission(request.user, 'agenda.manage_own'),
            delegaciones_gestion_compromiso(request),
        )
        request._gestion_compromisos = alcance
    total, territorial, propio, delegaciones = alcance
    return total or (
        compromiso.territorio_id in delegaciones and (
            territorial or (
                propio and compromiso.responsable_id == request.user.pk
                and compromiso.revision in (compromiso.REVISION_PENDIENTE, compromiso.REVISION_CORRECCION)
            )
        )
    )


def ajustar_puntaje_compromiso(compromiso, cantidad):
    from django.db.models import F
    from ficha_desempeno.models import Funcionario, ItemDesempeno

    if compromiso.actividad_revision_anterior_id and compromiso.actividad_revision_anterior.avance_aplicado:
        return
    if compromiso.item_id is not None and cantidad:
        items = ItemDesempeno.objects.filter(pk=compromiso.item_id)
        funcionarios = Funcionario.objects.filter(pk=compromiso.item.funcionario_id)
        if cantidad < 0:
            items = items.filter(avance__gt=0)
            funcionarios = funcionarios.filter(avance_actual__gt=0)
        items.update(avance=F('avance') + cantidad)
        funcionarios.update(avance_actual=F('avance_actual') + cantidad)


def mover_compromiso(compromiso, estado, observacion, request):
    """Aplica una transición sobre un compromiso bloqueado por el llamador."""
    from django.core.exceptions import ValidationError
    from auditoriaApp.services import registrar_evento
    from .models import Compromiso, CompromisoAvance

    if estado not in compromiso.estados_disponibles:
        raise ValidationError('El compromiso está bloqueado para ese cambio de estado.', code='invalid_transition')
    anterior = compromiso.estado
    if estado == Compromiso.ESTADO_REALIZADO:
        validar_envio_compromiso(compromiso)
        compromiso.programacion_id = compromiso.item.programacion_id
    compromiso.estado = estado
    compromiso.save(update_fields=['estado', 'programacion', 'version'])
    CompromisoAvance.objects.create(
        compromiso=compromiso, estado=estado, observacion=observacion, usuario=request.user,
    )
    registrar_evento('Cambio de estado de compromiso', request=request,
                     identificador_objetivo=str(compromiso.pk), valor_antiguo=anterior, valor_nuevo=estado)


def reenviar_a_revision(compromiso, request):
    from django.core.exceptions import ValidationError
    from auditoriaApp.services import registrar_evento

    if (compromiso.es_historico or compromiso.estado != compromiso.ESTADO_REALIZADO
            or compromiso.revision != compromiso.REVISION_CORRECCION):
        raise ValidationError('El compromiso no admite reenvío.', code='invalid_transition')
    validar_envio_compromiso(compromiso)
    compromiso.revision = compromiso.REVISION_PENDIENTE
    compromiso.save(update_fields=['revision', 'version'])
    registrar_evento('Compromiso reenviado a revisión', request=request,
                     identificador_objetivo=str(compromiso.pk))


def guardar_edicion_compromiso(compromiso, anterior, request):
    from django.core.exceptions import ValidationError
    from auditoriaApp.services import registrar_evento

    cambia_atribucion = (
        compromiso.responsable_id, compromiso.item_id, compromiso.territorio_id
    ) != (anterior.responsable_id, anterior.item_id, anterior.territorio_id)
    if cambia_atribucion and anterior.revision_por_actividad:
        raise ValidationError('La atribución histórica se conserva en la actividad asociada.', code='invalid_transition')
    if cambia_atribucion and compromiso.estado == compromiso.ESTADO_REALIZADO and not compromiso.item_id:
        raise ValidationError('Asigna un ítem vigente al nuevo responsable antes de guardar.', code='item_required')
    if compromiso.item_id:
        compromiso.programacion_id = compromiso.item.programacion_id
    elif compromiso.territorio_id != anterior.territorio_id:
        compromiso.programacion_id = programaciones_vigentes_compromisos().filter(
            delegacion_id=compromiso.territorio_id,
        ).values_list('pk', flat=True).first()
    if cambia_atribucion and anterior.revision in (compromiso.REVISION_ACEPTADA, compromiso.REVISION_RECHAZADA):
        if anterior.avance_por_revision_directa:
            ajustar_puntaje_compromiso(anterior, -1)
        compromiso.avance_revision_convertida = False
        compromiso.revision = compromiso.REVISION_PENDIENTE
        compromiso.verificado_en = None
        compromiso.verificador_id = None
    compromiso.save()
    registrar_evento('Compromiso editado', request=request, identificador_objetivo=str(compromiso.pk))
