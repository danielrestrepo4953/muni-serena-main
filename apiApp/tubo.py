from agenda_colectiva.services import filtrar_revision_vigente
from loginApp.security import delegacion_de


def delegacion_principal_activa(user):
    delegacion = delegacion_de(user)
    return delegacion if delegacion and delegacion.activo else None


def compromisos_tubo_moviles(request, queryset, *, alcance='local'):
    queryset = filtrar_revision_vigente(queryset).filter(territorio__activo=True)
    if alcance == 'global':
        return queryset
    delegacion = delegacion_principal_activa(request.user)
    return queryset.filter(territorio=delegacion) if delegacion else queryset.none()


def alcance_visible_tubo(user):
    from rolCRUDApp.decorators import user_has_role_permission

    return 'global' if user_has_role_permission(user, 'movil.vision_global') else 'local'


def delegaciones_visibles_tubo(user):
    from gestion_institucional.models import Delegacion

    activas = Delegacion.objects.filter(activo=True)
    if alcance_visible_tubo(user) == 'global':
        return activas
    principal = delegacion_principal_activa(user)
    return activas.filter(pk=principal.pk) if principal else activas.none()


def id_tubo(valor):
    import re

    if type(valor) not in (int, str) or not re.fullmatch(r'[1-9][0-9]{0,18}', str(valor)):
        return None
    entero = int(valor)
    return entero if entero <= 2**63 - 1 else None
