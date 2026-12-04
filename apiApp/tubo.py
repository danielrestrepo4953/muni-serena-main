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
