from django.conf import settings

from rolCRUDApp.models import UserRole

from .security import delegacion_activa_de


def contexto_delegacion(request):
    """Contexto de cabecera: delegación activa, delegaciones autorizadas y roles."""
    user = request.user
    vacio = {
        'delegacion_activa': None,
        'delegaciones_autorizadas': [],
        'roles_usuario': [],
        'periodo_medicion_actual': None,
        'mostrar_tour': False,
        'passkey_rp_id': settings.PASSKEY_RP_ID,
    }
    if not getattr(user, 'is_authenticated', False):
        return vacio

    profile = getattr(user, 'security_profile', None)
    if not profile or not profile.correo_verificado:
        return vacio

    roles = UserRole.objects.filter(user=user, rol__estado=True).select_related('rol')

    if user.is_superuser:
        from gestion_institucional.models import Delegacion
        autorizadas = list(Delegacion.objects.filter(activo=True))
    else:
        autorizadas = list(profile.delegaciones_autorizadas.filter(activo=True))
        if not autorizadas and profile.delegacion_id:
            autorizadas = [profile.delegacion]

    delegacion_activa = delegacion_activa_de(request)
    periodo_medicion_actual = None
    from configurarMetasApp.models import Periodo, periodo_vigente

    periodo = (
        periodo_vigente(delegacion=delegacion_activa)
        if delegacion_activa is not None
        else periodo_vigente()
    )
    if periodo is not None and periodo.estado == Periodo.ESTADO_ACTIVO:
        periodo_medicion_actual = periodo

    from calendarioApp.models import trimestre_vigente

    return {
        'delegacion_activa': delegacion_activa,
        'delegaciones_autorizadas': autorizadas,
        'roles_usuario': [r.rol.nombre for r in roles],
        'periodo_medicion_actual': periodo_medicion_actual,
        'trimestre_actual': trimestre_vigente(),
        'mostrar_tour': not profile.tour_completado and not profile.debe_cambiar_contrasena,
        'passkey_rp_id': settings.PASSKEY_RP_ID,
    }
