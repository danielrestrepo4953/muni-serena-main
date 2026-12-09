from agenda_colectiva.services import filtrar_revision_vigente
from loginApp.security import delegacion_de
from rolCRUDApp.decorators import user_has_role_permission

from .permisos_alcance import puede_leer_global


VISION_GLOBAL_TUBO = 'movil.vision_global'


def delegacion_principal_activa(user):
    delegacion = delegacion_de(user)
    return delegacion if delegacion and delegacion.activo else None


def compromisos_tubo_moviles(request, queryset, *, alcance='local'):
    queryset = filtrar_revision_vigente(queryset).filter(territorio__activo=True)
    if alcance == 'global':
        return queryset
    delegacion = delegacion_principal_activa(request.user)
    return queryset.filter(territorio=delegacion) if delegacion else queryset.none()


def alcance_visible_tubo(user, *, lectura=False):
    permiso = puede_leer_global if lectura else user_has_role_permission
    return 'global' if permiso(user, VISION_GLOBAL_TUBO) else 'local'


def territorio_operativo_tubo(user, territorio_id):
    if alcance_visible_tubo(user) == 'global':
        return True
    principal = delegacion_principal_activa(user)
    return bool(principal and principal.pk == territorio_id)


def delegaciones_visibles_tubo(user, *, lectura=False):
    from gestion_institucional.models import Delegacion

    activas = Delegacion.objects.filter(activo=True)
    if alcance_visible_tubo(user, lectura=lectura) == 'global':
        return activas
    principal = delegacion_principal_activa(user)
    return activas.filter(pk=principal.pk) if principal else activas.none()


def id_tubo(valor):
    import re

    if type(valor) not in (int, str) or not re.fullmatch(r'[1-9][0-9]{0,18}', str(valor)):
        return None
    entero = int(valor)
    return entero if entero <= 2**63 - 1 else None


def filtrar_busqueda_compromisos(queryset, consulta):
    import re
    import unicodedata

    from django.db.models import CharField, Q
    from django.db.models.functions import Cast

    from atencion_social.models import CasoSocialRutPrefijo
    from sgr_project.busqueda import filtro_rut, prefijo_rut
    from vecinosApp.models import VecinoRutPrefijo

    folio = re.fullmatch(r'(?:comp[\s_-]*|#\s*)([0-9]+)', consulta, re.IGNORECASE)
    if folio:
        return queryset.annotate(folio_texto=Cast('pk', CharField())).filter(folio_texto__startswith=folio[1])
    if re.match(r'^(?:comp[\s_-]*$|comp[\s_-]*[0-9]|#)', consulta, re.IGNORECASE):
        return queryset.none()

    def normalizar_nombre(texto):
        texto = unicodedata.normalize('NFKD', texto.casefold())
        return ' '.join(''.join(c for c in texto if not unicodedata.combining(c)).split())

    def digitos_telefono(texto):
        digitos = re.sub(r'[^0-9]', '', texto)
        if digitos.startswith('56') and (texto.lstrip().startswith('+') or len(digitos) == 11):
            return digitos[2:]
        return digitos

    filtro = filtro_rut(consulta, 'vecino_padron__rut_hash') | filtro_rut(consulta, 'caso_social__rut_vecino_hash')
    prefijo = prefijo_rut(consulta)
    if prefijo:
        longitud, huella = prefijo
        filtro |= Q(vecino_padron_id__in=VecinoRutPrefijo.objects.filter(
            longitud=longitud, huella=huella,
        ).values('vecino_id'))
        filtro |= Q(caso_social_id__in=CasoSocialRutPrefijo.objects.filter(
            longitud=longitud, huella=huella,
        ).values('caso_id'))
    coincidencias = set(queryset.filter(filtro).values_list('pk', flat=True)) if filtro else set()

    nombre = normalizar_nombre(consulta)
    telefono = digitos_telefono(consulta) if re.fullmatch(r'[+0-9 ().-]+', consulta) else ''
    folio_numerico = consulta if consulta.isascii() and consulta.isdigit() else ''
    # El teléfono está cifrado. Solo se leen las filas que ya pasaron el filtro de alcance.
    candidatos = queryset.select_related(None).prefetch_related(None).only('pk', 'vecino', 'telefono')
    for compromiso in candidatos.iterator(chunk_size=250):
        if (
            (nombre and nombre in normalizar_nombre(compromiso.vecino))
            or (folio_numerico and str(compromiso.pk).startswith(folio_numerico))
            or (len(telefono) >= 3 and telefono in digitos_telefono(compromiso.telefono_visible or ''))
        ):
            coincidencias.add(compromiso.pk)
    return queryset.filter(pk__in=coincidencias)
