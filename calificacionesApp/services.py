import csv
import io
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError

from .models import FACTORES, CalificacionTributaria

MAX_FILAS_CSV = 500
COLUMNAS_FACTORES = {str(i): f'factor_{i}' for i in FACTORES}
MERCADOS_VALIDOS = {valor.lower(): valor for valor, _ in CalificacionTributaria.MERCADOS}

CAMPOS_BASE = {
    'ejercicio': 'ejercicio',
    'mercado': 'mercado',
    'instrumento': 'instrumento',
    'fecha': 'fecha_pago',
    'secuencia': 'secuencia_evento',
    'numero de dividendo': 'dividendo',
    'dividendo': 'dividendo',
    'tipo sociedad': 'tipo_sociedad',
    'valor historico': 'valor_historico',
}

COLUMNAS_OBLIGATORIAS = ('ejercicio', 'mercado', 'instrumento', 'secuencia_evento')


def _normalizar(texto):
    return (texto or '').strip().lower().replace('_', ' ').replace('.', '')


def _mapa_columnas(cabeceras):
    mapa = {}
    for cabecera in cabeceras:
        clave = _normalizar(cabecera)
        if clave in CAMPOS_BASE:
            mapa[cabecera] = CAMPOS_BASE[clave]
            continue
        if clave.startswith('factor'):
            numero = clave.replace('factor', '').strip()
            if numero in COLUMNAS_FACTORES:
                mapa[cabecera] = COLUMNAS_FACTORES[numero]
    return mapa


def parse_csv(contenido, max_filas=MAX_FILAS_CSV):
    """Devuelve filas serializables y errores que impiden importar el archivo."""
    try:
        texto = contenido.decode('utf-8-sig') if isinstance(contenido, bytes) else contenido
        return _leer_csv(csv.DictReader(io.StringIO(texto, newline=''), strict=True), max_filas)
    except (csv.Error, UnicodeDecodeError):
        return [], ['El archivo debe ser un CSV válido codificado en UTF-8.']


def _leer_csv(lector, max_filas):
    if not lector.fieldnames:
        return [], ['El archivo no contiene encabezados.']

    mapa = _mapa_columnas(lector.fieldnames)
    faltantes = [c for c in COLUMNAS_OBLIGATORIAS if c not in mapa.values()]
    if faltantes:
        return [], [f'Faltan columnas obligatorias en el archivo: {", ".join(faltantes)}.']

    filas = []
    for fila in lector:
        if len(filas) >= max_filas:
            return [], [f'El archivo supera el máximo de {max_filas} filas de datos.']
        datos = {campo: (fila.get(cabecera) or '').strip() for cabecera, campo in mapa.items()}
        datos['linea'] = lector.line_num
        datos['mercado'] = MERCADOS_VALIDOS.get(datos['mercado'].lower(), datos['mercado'])
        errores = validar_fila(datos)
        if None in fila:
            errores.append('La fila tiene más columnas que el encabezado.')
        datos.update(errores=errores, valida=not errores)
        filas.append(datos)
    if not filas:
        return [], ['El archivo no contiene filas de datos.']
    return filas, []


def validar_fila(datos, origen=None):
    valores = _valores_fila(datos, None, origen)
    registro = CalificacionTributaria(
        **valores,
        ejercicio=datos.get('ejercicio'),
        mercado=datos.get('mercado'),
        secuencia_evento=datos.get('secuencia_evento'),
        dividendo=datos.get('dividendo', ''),
    )
    errores = []
    try:
        registro.clean_fields()
    except ValidationError as error:
        campos = {campo.name: campo.verbose_name for campo in registro._meta.fields}
        errores.extend(
            f'{campos[campo]}: {mensaje}'
            for campo, mensajes in error.message_dict.items()
            for mensaje in mensajes
        )

    suma = Decimal('0')
    for i in FACTORES:
        try:
            numero = Decimal(valores['factores'][str(i)])
        except InvalidOperation:
            errores.append(f'El factor {i} no es numérico.')
            continue
        if not numero.is_finite() or not 0 <= numero <= 1:
            errores.append(f'El factor {i} debe ser un número finito entre 0 y 1.')
        elif 8 <= i <= 16:
            suma += numero
    if suma > Decimal('1.00000001'):
        errores.append('La suma de los factores 8 al 16 supera 1.')
    return errores


def clave_de(datos):
    return (
        datos.get('ejercicio'),
        datos.get('mercado'),
        datos.get('instrumento'),
        datos.get('secuencia_evento'),
        datos.get('dividendo') or '',
    )


def _valores_fila(datos, usuario, origen):
    factores = {str(i): str(datos.get(f'factor_{i}', '0') or '0') for i in FACTORES}
    return {
        'origen': origen or datos.get('origen') or CalificacionTributaria.ORIGEN_CORREDOR,
        'instrumento': datos.get('instrumento', ''),
        'fecha_pago': datos.get('fecha_pago') or None,
        'descripcion': datos.get('descripcion', ''),
        'tipo_sociedad': datos.get('tipo_sociedad', ''),
        'valor_historico': datos.get('valor_historico') or 0,
        'factores': factores,
        'fuente': CalificacionTributaria.FUENTE_ARCHIVO,
        'es_local': True,
        'creado_por': usuario,
    }


def aplicar_fila(datos, usuario, origen=None):
    """Crea o actualiza la calificación usando la llave del HDU."""
    return CalificacionTributaria.objects.update_or_create(
        ejercicio=datos.get('ejercicio'),
        mercado=datos.get('mercado'),
        instrumento=datos.get('instrumento', ''),
        secuencia_evento=datos.get('secuencia_evento', ''),
        dividendo=datos.get('dividendo') or '',
        defaults=_valores_fila(datos, usuario, origen),
    )
