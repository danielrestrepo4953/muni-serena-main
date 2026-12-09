from django.utils import timezone
from django.db.models import F

from agenda_colectiva.models import Compromiso, CompromisoAvance
from agenda_colectiva.services import ajustar_puntaje_compromiso
from auditoriaApp.services import registrar_evento
from gestorPeriodosApp.models import ProgramacionPeriodo


def programacion_activa(programacion):
    hoy = timezone.localdate()
    return bool(
        programacion and programacion.estado == ProgramacionPeriodo.ESTADO_ACTIVO
        and programacion.inicio_real and programacion.inicio_real <= hoy <= programacion.fecha_fin
    )


def registrar_verificacion_compromiso(compromiso, estado, comentario, request):
    avance_anterior = bool(compromiso.actividad_revision_anterior_id and
                            compromiso.actividad_revision_anterior.avance_aplicado)
    aplicar_avance = estado == Compromiso.REVISION_ACEPTADA and not avance_anterior
    ajustar_puntaje_compromiso(compromiso, int(aplicar_avance) - int(compromiso.avance_por_revision_directa))
    Compromiso.objects.filter(pk=compromiso.pk).update(
        revision=estado, comentario_revision=comentario, verificador=request.user,
        avance_revision_convertida=bool(compromiso.actividad_revision_anterior_id and aplicar_avance),
        verificado_en=timezone.now(), version=F('version') + 1,
    )
    CompromisoAvance.objects.create(
        compromiso=compromiso, estado=compromiso.estado, usuario=request.user,
        observacion=f'Revisión: {estado}. {comentario}'.strip(),
    )
    registrar_evento(
        'Compromiso verificado', request=request, identificador_objetivo=str(compromiso.pk),
        valor_antiguo=compromiso.revision, valor_nuevo=estado,
    )
