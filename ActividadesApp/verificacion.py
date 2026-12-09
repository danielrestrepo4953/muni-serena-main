from django.db.models import F
from django.utils import timezone

from ficha_desempeno.models import Funcionario

from .models import Actividad, VerificacionActividad


def registrar_verificacion_actividad(actividad, nuevo_estado, observacion, verificador, periodo_cerrado):
    actividad.estado = nuevo_estado
    actividad.verificador = verificador
    actividad.verificado_en = timezone.now()
    actividad.observacion_verificacion = observacion
    campos = [
        'estado', 'verificador', 'verificado_en', 'observacion_verificacion',
    ]

    if (
        not periodo_cerrado
        and nuevo_estado == Actividad.ESTADO_APROBADA
        and not actividad.avance_aplicado
    ):
        if actividad.item_id and actividad.funcionario_id:
            ItemDesempeno = actividad.item.__class__
            ItemDesempeno.objects.filter(pk=actividad.item_id).update(
                avance=F('avance') + actividad.cantidad,
            )
            Funcionario.objects.filter(pk=actividad.funcionario_id).update(
                avance_actual=F('avance_actual') + actividad.cantidad,
            )
        actividad.avance_aplicado = True
        actividad.aplicado_en = timezone.now()
        campos += ['avance_aplicado', 'aplicado_en']

    if (
        not periodo_cerrado
        and nuevo_estado in (Actividad.ESTADO_RECHAZADA, Actividad.ESTADO_CORRECCION)
        and actividad.avance_aplicado
    ):
        if actividad.item_id and actividad.funcionario_id:
            ItemDesempeno = actividad.item.__class__
            ItemDesempeno.objects.filter(pk=actividad.item_id).update(
                avance=F('avance') - actividad.cantidad,
            )
            Funcionario.objects.filter(pk=actividad.funcionario_id).update(
                avance_actual=F('avance_actual') - actividad.cantidad,
            )
        actividad.avance_aplicado = False
        actividad.aplicado_en = None
        campos += ['avance_aplicado', 'aplicado_en']

    actividad.save(update_fields=list(dict.fromkeys(campos)))
    VerificacionActividad.objects.create(
        actividad=actividad,
        estado=nuevo_estado,
        verificador=verificador,
        observacion=observacion,
    )
