from django.db.models import F

from auditoriaApp.services import registrar_evento
from ficha_desempeno.models import Funcionario, ItemDesempeno


def enviar_actividad_a_papelera(actividad, request):
    """Retira una actividad cuyo registro está bloqueado por el llamador."""
    if actividad.avance_aplicado:
        if actividad.item_id:
            ItemDesempeno.objects.filter(pk=actividad.item_id).update(avance=F('avance') - actividad.cantidad)
        Funcionario.objects.filter(pk=actividad.funcionario_id).update(
            avance_actual=F('avance_actual') - actividad.cantidad,
        )
        actividad.avance_aplicado = False
        actividad.aplicado_en = None
        actividad.save(update_fields=['avance_aplicado', 'aplicado_en'])
    referencia = actividad.pk
    actividad.delete(user=request.user)
    registrar_evento('Actividad eliminada (recuperable)', request=request, identificador_objetivo=str(referencia))
