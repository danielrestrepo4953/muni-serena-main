from agenda_colectiva.services import filtrar_revision_vigente
from loginApp.security import delegacion_de


def compromisos_tubo_moviles(request, queryset, *, alcance='local'):
    queryset = filtrar_revision_vigente(queryset).filter(territorio__activo=True)
    if alcance == 'global':
        return queryset
    delegacion = delegacion_de(request.user)
    return queryset.filter(territorio=delegacion) if delegacion else queryset.none()
