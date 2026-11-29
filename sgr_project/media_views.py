"""Servido de archivos MEDIA con control de sesión y delegación.

No se sirve ningún archivo que no esté registrado en un modelo y cuya
delegación no coincida con la delegación activa del usuario. Esto evita
enumerar `/media/` y acceder a evidencias de otros territorios.
"""

import mimetypes
from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404

from ActividadesApp.models import EvidenciaActividad
from agenda_colectiva.services import puede_consultar_adjuntos, puede_gestionar_adjuntos_en_peticion
from auditoriaApp.services import registrar_evento
from correspondenciaApp.models import Carta
from evidenciasApp.models import Evidencia
from rolCRUDApp.decorators import user_has_role_permission
from loginApp.security import delegacion_activa_de, delegacion_de, es_vision_global


def _delegacion_de_evidencia(evidencia):
    if evidencia.delegacion_id:
        return evidencia.delegacion
    if evidencia.subido_por_id:
        return delegacion_de(evidencia.subido_por)
    return None


def _delegacion_de_evidencia_actividad(evidencia):
    if evidencia.actividad.funcionario_id and evidencia.actividad.funcionario.delegacion_id:
        return evidencia.actividad.funcionario.delegacion
    if evidencia.subido_por_id:
        return delegacion_de(evidencia.subido_por)
    return None


def _puede_ver(request, delegacion, propietario_id=None):
    if es_vision_global(request.user):
        return True
    if propietario_id and request.user.pk == propietario_id:
        return True
    actual = delegacion_activa_de(request) or delegacion_de(request.user)
    return bool(actual and delegacion and actual.pk == delegacion.pk)


def _buscar_autorizado(request, ruta):
    evidencia = (
        Evidencia.objects.filter(imagen=ruta)
        .select_related('delegacion', 'subido_por__security_profile', 'compromiso__programacion')
        .first()
    )
    if evidencia is not None:
        if evidencia.compromiso_id:
            if user_has_role_permission(request.user, 'agenda.view'):
                return puede_consultar_adjuntos(request, evidencia.compromiso)
            if puede_gestionar_adjuntos_en_peticion(request, evidencia.compromiso):
                return True
        return _puede_ver(
            request, _delegacion_de_evidencia(evidencia), evidencia.subido_por_id,
        )

    evidencia_actividad = (
        EvidenciaActividad.objects.filter(archivo=ruta)
        .select_related(
            'actividad__funcionario__delegacion', 'actividad__compromiso__programacion',
            'subido_por__security_profile',
        )
        .first()
    )
    if evidencia_actividad is not None:
        compromiso = evidencia_actividad.actividad.compromiso
        if compromiso and (puede_consultar_adjuntos(request, compromiso)
                           or puede_gestionar_adjuntos_en_peticion(request, compromiso)):
            return True
        if compromiso and user_has_role_permission(request.user, 'agenda.view') and not any(
            user_has_role_permission(request.user, permiso) for permiso in ('evidencias.view', 'actividades.view')
        ):
            return False
        return _puede_ver(
            request,
            _delegacion_de_evidencia_actividad(evidencia_actividad),
            evidencia_actividad.subido_por_id,
        )

    carta = Carta.objects.filter(archivo=ruta).select_related('territorio').first()
    if carta is not None:
        return _puede_ver(request, carta.territorio)

    return False


@login_required
def servir_media(request, path):
    raiz = Path(settings.MEDIA_ROOT).resolve()
    destino = (raiz / path).resolve()

    # Bloquea traversal y symlinks que salgan de MEDIA_ROOT.
    if destino != raiz and raiz not in destino.parents:
        raise Http404
    if not destino.is_file():
        raise Http404

    if not _buscar_autorizado(request, path):
        registrar_evento(
            'Acceso a archivo denegado', request=request,
            identificador_objetivo=path[:200],
        )
        raise Http404

    tipo, _ = mimetypes.guess_type(destino.name)
    return FileResponse(
        open(destino, 'rb'),
        content_type=tipo or 'application/octet-stream',
    )
