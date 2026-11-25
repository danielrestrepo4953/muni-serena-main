"""Búsqueda inteligente: texto, RUT (índice ciego) y códigos (COMP-, ACT-, EVI-...)."""

import re

from django.db.models import Q

from .crypto import huella_rut, indice_ciego


def normalizar_rut(valor):
    """Devuelve (cuerpo, dv) si el texto parece un RUT; None en caso contrario."""
    valor = (valor or '').strip()
    if not re.fullmatch(r'[0-9. ]+-?[0-9Kk]', valor):
        return None
    limpio = re.sub(r'[^0-9Kk]', '', valor).upper()
    if not re.fullmatch(r'\d{7,8}[0-9K]', limpio):
        return None
    return limpio[:-1], limpio[-1]


def es_rut(valor):
    return normalizar_rut(valor) is not None


def variantes_rut(valor):
    """Formatos habituales del RUT (con y sin puntos/guiones)."""
    partes = normalizar_rut(valor)
    if not partes:
        return []
    cuerpo, dv = partes
    con_puntos = f'{int(cuerpo):,}'.replace(',', '.')
    return [
        f'{con_puntos}-{dv}',
        f'{cuerpo}-{dv}',
        f'{cuerpo}{dv}',
        f'{con_puntos}{dv}',
    ]


def hashes_rut(valor):
    """Hashes de RUT para campos con índice ciego en cualquiera de sus formatos."""
    if not es_rut(valor):
        return []
    hashes = {huella_rut(valor)}
    hashes.update(indice_ciego(variante) for variante in variantes_rut(valor))
    return [h for h in hashes if h]


def codigo(valor):
    """Devuelve (prefijo, número) si el texto parece un código tipo COMP-12."""
    coincidencia = re.fullmatch(r'\s*([A-Za-z]{2,6})[\s_-]*(\d+)\s*', valor or '')
    if not coincidencia:
        return None
    return coincidencia.group(1).upper(), int(coincidencia.group(2))


def filtro_texto(consulta, *campos):
    """OR de búsquedas parciales sobre los campos indicados."""
    filtro = Q()
    for campo in campos:
        filtro |= Q(**{f'{campo}__icontains': consulta})
    return filtro


def filtro_rut(consulta, campo_hash):
    """Filtro por RUT usando los hashes ciegos en todos sus formatos."""
    hashes = hashes_rut(consulta)
    return Q(**{f'{campo_hash}__in': hashes}) if hashes else Q()


def prefijo_rut(consulta, longitud_minima=3):
    """Busca cuerpos de hasta ocho dígitos incluso si parecen un RUT corto."""
    from .crypto import huella_prefijo_rut

    consulta = (consulta or '').strip()
    if not re.fullmatch(r'[0-9. ]+-?', consulta):
        return None
    limpio = re.sub(r'[^0-9]', '', consulta)
    if not longitud_minima <= len(limpio) <= 8:
        return None
    return len(limpio), huella_prefijo_rut(limpio)


def filtro_codigo(consulta, campo='codigo'):
    """Filtro por código exacto/parcial y, si trae número, también por PK."""
    filtro = Q(**{f'{campo}__icontains': consulta})
    detalle = codigo(consulta)
    if detalle:
        _, numero = detalle
        filtro |= Q(pk=numero)
        filtro |= Q(**{f'{campo}__endswith': str(numero)})
    elif consulta.isdigit():
        filtro |= Q(pk=int(consulta))
    return filtro


def filtro_pk(consulta):
    """Filtro por PK cuando la consulta trae un código o un número."""
    detalle = codigo(consulta)
    if detalle:
        return Q(pk=detalle[1])
    if consulta.isdigit():
        return Q(pk=int(consulta))
    return Q()
