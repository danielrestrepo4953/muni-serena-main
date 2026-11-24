import csv
import io
from decimal import Decimal, InvalidOperation

from .models import FACTORES, CalificacionTributaria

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
            if numero.isdigit() and int(numero) in FACTORES:
                mapa[cabecera] = f'factor_{int(numero)}'
    return mapa


def parse_csv(contenido, max_filas=500):
    """Interpreta el CSV y devuelve (filas, errores_globales).

    Cada fila es un dict serializable con los campos normalizados, la lista de
    errores detectados y el estado de validación previa (previsualización).
    """
    texto = contenido.decode('utf-8-sig', errors='replace') if isinstance(contenido, bytes) else contenido
    lector = csv.DictReader(io.StringIO(texto))
    if not lector.fieldnames:
        return [], ['El archivo no contiene encabezados.']

    mapa = _mapa_columnas(lector.fieldnames)
    faltantes = [c for c in COLUMNAS_OBLIGATORIAS if c not in mapa.values()]
    if faltantes:
        return [], [f'Faltan columnas obligatorias en el archivo: {", ".join(faltantes)}.']

    filas = []
    for indice, fila in enumerate(lector, start=2):
        datos = {'linea': indice, 'errores': []}
        for cabecera, campo in mapa.items():
            datos[campo] = (fila.get(cabecera) or '').strip()

        datos['origen'] = datos.get('origen') or CalificacionTributaria.ORIGEN_CORREDOR

        try:
            datos['ejercicio'] = int(datos.get('ejercicio') or 0)
        except (TypeError, ValueError):
            datos['errores'].append('El ejercicio debe ser numérico.')

        mercado = (datos.get('mercado') or '').strip()
        if mercado.lower() in MERCADOS_VALIDOS:
            datos['mercado'] = MERCADOS_VALIDOS[mercado.lower()]
        else:
            datos['errores'].append(f'Mercado no reconocido: "{mercado}".')

        if not datos.get('instrumento'):
            datos['errores'].append('El instrumento es obligatorio.')
        if not datos.get('secuencia_evento'):
            datos['errores'].append('La secuencia del evento es obligatoria.')

        suma = Decimal('0')
        for i in FACTORES:
            clave = f'factor_{i}'
            valor = datos.get(clave)
            if valor in (None, ''):
                datos[clave] = '0'
                continue
            try:
                numero = Decimal(str(valor))
            except (InvalidOperation, TypeError, ValueError):
                datos['errores'].append(f'El factor {i} no es numérico.')
                datos[clave] = '0'
                continue
            if numero < 0 or numero > 1:
                datos['errores'].append(f'El factor {i} debe estar entre 0 y 1.')
            if 8 <= i <= 16:
                suma += numero
        if suma > Decimal('1.00000001'):
            datos['errores'].append('La suma de los factores 8 al 16 supera 1.')

        datos['valida'] = not datos['errores']
        filas.append(datos)
        if len(filas) >= max_filas:
            break

    return filas, []


def clave_de(datos):
    return (
        datos.get('ejercicio'),
        datos.get('mercado'),
        datos.get('instrumento'),
        datos.get('secuencia_evento'),
        datos.get('dividendo') or '',
    )


def aplicar_fila(datos, usuario, origen=None):
    """Crea o actualiza la calificación usando la llave del HDU. Devuelve (objeto, creado)."""
    factores = {str(i): str(datos.get(f'factor_{i}', '0') or '0') for i in FACTORES}
    valores = {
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
    return CalificacionTributaria.objects.update_or_create(
        ejercicio=datos.get('ejercicio'),
        mercado=datos.get('mercado'),
        instrumento=datos.get('instrumento', ''),
        secuencia_evento=datos.get('secuencia_evento', ''),
        dividendo=datos.get('dividendo') or '',
        defaults=valores,
    )
