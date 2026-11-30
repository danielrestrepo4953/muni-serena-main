from django.conf import settings

from rolCRUDApp.models import UserRole

from .security import (MODULOS_CON_ALCANCE, delegacion_activa_de, delegaciones_para_sesion,
                       es_vision_global, periodo_medicion_activo, puede_elegir_alcance)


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

    autorizadas = list(delegaciones_para_sesion(user))

    delegacion_activa = delegacion_activa_de(request)
    modulo = getattr(getattr(request, 'resolver_match', None), 'url_name', None)

    return {
        'delegacion_activa': delegacion_activa,
        'delegaciones_autorizadas': autorizadas,
        'puede_cambiar_delegacion_global': es_vision_global(user),
        'roles_usuario': [r.rol.nombre for r in roles],
        'periodo_medicion_actual': periodo_medicion_activo(delegacion_activa),
        'mostrar_alcance_listado': modulo in MODULOS_CON_ALCANCE and puede_elegir_alcance(user, modulo),
        'alcance_listado_local': request.session.get('alcance_listados') == 'delegacion',
        'mostrar_tour': not profile.tour_completado and not profile.debe_cambiar_contrasena,
        'passkey_rp_id': settings.PASSKEY_RP_ID,
    }
