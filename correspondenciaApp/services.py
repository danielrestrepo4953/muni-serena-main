from datetime import timedelta

from django.core.exceptions import ValidationError

from agenda_colectiva.models import Compromiso
from auditoriaApp.services import registrar_evento


def crear_compromiso_automatico(carta, user=None):
    if carta.territorio_id is None or carta.responsable_id is None:
        raise ValidationError('La carta debe tener un responsable con territorio asignado.')

    responsable = carta.responsable
    fecha_compromiso = carta.fecha_actividad or (
        carta.fecha_respuesta or carta.fecha_recepcion + timedelta(days=carta.dias_plazo)
    )
    descripcion = f'Carta {carta.codigo}: {carta.asunto}'
    return Compromiso.objects.create(
        vecino=carta.remitente[:120],
        telefono=carta.fono_contacto or '',
        fecha_solicitud=carta.fecha_recepcion,
        tipo_tubo='Cartas',
        unidad=carta.unidad,
        territorio_id=carta.territorio_id,
        descripcion=descripcion,
        estado=Compromiso.ESTADO_INGRESADO,
        fecha_compromiso=fecha_compromiso,
        responsable=responsable.cuenta if responsable and responsable.cuenta_id else None,
        creado_por=user,
    )


def dependencias_operativas(compromiso):
    return {
        'actividades': compromiso.actividades_app.count(),
        'evidencias': compromiso.evidencias.count(),
    }


def validar_eliminacion_compromiso_automatico(compromiso):
    from django.db import transaction

    with transaction.atomic():
        compromiso = Compromiso.objects.select_for_update().get(pk=compromiso.pk)
        if not compromiso.editable or compromiso.estado == Compromiso.ESTADO_REALIZADO:
            raise ValidationError('El compromiso está bloqueado para eliminación.')
        dependencias = dependencias_operativas(compromiso)
        if dependencias['actividades'] or dependencias['evidencias']:
            raise ValidationError(
                'No se puede eliminar el compromiso automático porque tiene '
                f"{dependencias['actividades']} actividad(es) y "
                f"{dependencias['evidencias']} evidencia(s) vinculadas. "
                'Resuelve esos vínculos antes de continuar.'
            )
        return compromiso


def sincronizar_compromiso_automatico(compromiso, carta, cambio_contexto=False):
    from django.db import transaction

    with transaction.atomic():
        compromiso = Compromiso.objects.select_for_update().get(pk=compromiso.pk)
        responsable = carta.responsable.cuenta if carta.responsable.cuenta_id else None
        cambia_contexto = (
            cambio_contexto
            or compromiso.territorio_id != carta.territorio_id
            or compromiso.responsable_id != (responsable.pk if responsable else None)
        )
        dependencias = dependencias_operativas(compromiso)
        if cambia_contexto and (dependencias['actividades'] or dependencias['evidencias']):
            raise ValidationError(
                'No se puede cambiar el territorio o responsable de la carta porque su '
                'compromiso automático tiene '
                f"{dependencias['actividades']} actividad(es) y "
                f"{dependencias['evidencias']} evidencia(s) vinculadas."
            )

        valores_anteriores = (
            compromiso.territorio_id,
            compromiso.responsable_id,
            compromiso.fecha_solicitud,
            compromiso.fecha_compromiso,
        )
        compromiso.territorio_id = carta.territorio_id
        compromiso.responsable = responsable
        compromiso.fecha_solicitud = carta.fecha_recepcion
        compromiso.fecha_compromiso = carta.fecha_actividad or carta.fecha_respuesta or (
            carta.fecha_recepcion + timedelta(days=carta.dias_plazo)
        )
        valores_nuevos = (
            compromiso.territorio_id,
            compromiso.responsable_id,
            compromiso.fecha_solicitud,
            compromiso.fecha_compromiso,
        )
        if valores_nuevos != valores_anteriores:
            if not compromiso.editable:
                raise ValidationError('El compromiso está bloqueado para edición.')
            if cambia_contexto:
                from agenda_colectiva.services import programaciones_vigentes_compromisos

                compromiso.item_id = None
                compromiso.programacion_id = programaciones_vigentes_compromisos().filter(
                    delegacion_id=compromiso.territorio_id,
                ).values_list('pk', flat=True).first()
            compromiso.save()
        return compromiso


def eliminar_compromiso_automatico(compromiso, carta, request=None):
    from django.db import transaction

    with transaction.atomic():
        compromiso = validar_eliminacion_compromiso_automatico(compromiso)

        registrar_evento(
            'Compromiso automático de carta eliminado',
            request=request,
            identificador_objetivo=str(compromiso.pk),
            valor_antiguo=f'Carta {carta.codigo} · compromiso COMP-{compromiso.pk}',
            valor_nuevo='Compromiso automático eliminado al cambiar o borrar la carta.',
        )
        compromiso.delete()
