import re
import unicodedata

from django.core.exceptions import ValidationError

_VOCALES = 'aeiouáéíóúü'
_LETRAS = 'A-Za-zÁÉÍÓÚáéíóúÑñÜü'
_RE_LETRAS = re.compile(f'[{_LETRAS}]+')
_RE_VOCAL = re.compile(f'[{_VOCALES}]', re.IGNORECASE)
_RE_CONSECUTIVAS = re.compile('[bcdfghjklmnpqrstvwxyzñ]{4,}', re.IGNORECASE)
_RE_REPETIDAS = re.compile(r'(.)\1{2,}', re.DOTALL)
# Cadenas de teclado "machacadas" que no corresponden a nombres reales.
_MASH = {
    'asdf', 'asdfg', 'asdfgh', 'asdfghjkl', 'qwer', 'qwert', 'qwerty', 'qwertyui',
    'zxcv', 'zxcvb', 'zxcvbn', 'zxcvbnm', 'qazwsx', 'wsxedc', 'poiuyt', 'lkjhgf',
    'mnbvcxz', 'qwertz', 'hjkl', 'sdfg', 'dfdf', 'fghj', 'ghjk', 'rtyu', 'tyui',
    'yuio', 'uiop', 'opas', 'jklñ', 'asda', 'dsad', 'zxcz', 'cvbc', 'qweq', 'fdgh',
}


def normalizar_texto(valor):
    """Devuelve el texto en minúsculas y sin acentos, para comparar cargos/roles."""
    texto = unicodedata.normalize('NFKD', str(valor or '')).encode('ascii', 'ignore').decode()
    return texto.strip().lower()


def es_cargo_alcalde(valor):
    """True si el texto (cargo o rol) corresponde al Alcalde/Alcaldesa."""
    return 'alcalde' in normalizar_texto(valor)


def _texto_coherente(valor, min_letras=3):
    """Heurística anti-sinsentido: rechaza cadenas de letras al azar (tipo "asdf qwer").

    Reglas:
    - Rechaza 4+ consonantes seguidas y 3+ caracteres repetidos.
    - Rechaza palabras que están en la lista de "machaque" de teclado (asdf, qwerty, zxcvb...).
    - Por palabra alfabética: 1-2 letras se permiten (partículas: "y", "de", "la");
      3 o más letras exigen al menos una vocal; 4+ letras exigen vocales >= 25%.
    Los tokens sin letras (números/símbolos) no se evalúan aquí.
    """
    limpio = str(valor or '').strip()
    if len(limpio) < min_letras:
        return False
    if _RE_CONSECUTIVAS.search(limpio) or _RE_REPETIDAS.search(limpio):
        return False

    for palabra in re.split(r'\s+', limpio):
        nucleo = ''.join(_RE_LETRAS.findall(palabra))
        if not nucleo:
            continue
        if normalizar_texto(nucleo) in _MASH:
            return False
        vocales = len(re.findall(f'[{_VOCALES}]', nucleo, re.IGNORECASE))
        largo = len(nucleo)
        if largo <= 2:
            continue
        if vocales < 1:
            return False
        if largo >= 4 and vocales * 4 < largo:
            return False
        # Palabras largas casi sin vocales (>75% consonantes): "machaque" de teclado.
        if largo >= 5 and (largo - vocales) * 4 > largo * 3:
            return False
    return True


def validar_sin_caracteres_especiales(valor):
    """Solo permite letras (con acentos), números, espacios, puntos y guiones."""
    if not re.fullmatch(r'[A-Za-zÁÉÍÓÚáéíóúÑñÜü0-9 .\-]+', valor or ''):
        raise ValidationError('No se permiten caracteres especiales (solo letras, números, espacios, puntos y guiones).')


def validar_rut(valor):
    """Valida el formato y el dígito verificador de un RUT chileno."""
    rut = (valor or '').strip()
    limpio = rut.replace('.', '').replace('-', '').replace(' ', '').upper()
    if not re.fullmatch(r'[0-9]{7,8}[0-9K]', limpio):
        raise ValidationError('Ingrese un RUT válido (ej: 12.345.678-9).')

    cuerpo = limpio[:-1]
    dv = limpio[-1]
    suma = 0
    multiplicador = 2
    for digito in reversed(cuerpo):
        suma += int(digito) * multiplicador
        multiplicador = 2 if multiplicador == 7 else multiplicador + 1

    resto = 11 - (suma % 11)
    dv_calculado = 'K' if resto == 10 else ('0' if resto == 11 else str(resto))

    if dv != dv_calculado:
        raise ValidationError(f'El RUT no es válido: el dígito verificador debe ser "{dv_calculado}".')


def validar_nombre(valor):
    """Nombre de persona: solo letras (con acentos) y espacios, con coherencia anti-sinsentido."""
    if not valor:
        return
    if not re.fullmatch(r'[A-Za-zÁÉÍÓÚáéíóúÑñÜü ]+', valor.strip()):
        raise ValidationError('El nombre solo puede contener letras y espacios (sin números ni caracteres especiales).')
    if not _texto_coherente(valor, 3):
        raise ValidationError('Ingrese un nombre válido: no se permiten caracteres al azar.')


def validar_texto_coherente(valor):
    """Título/nombre de catálogo: permite números, puntos y guiones, pero rechaza texto al azar."""
    if not valor:
        return
    if not _texto_coherente(valor, 3):
        raise ValidationError('Ingrese un texto válido: no se permiten caracteres al azar.')


def validar_direccion(valor):
    """Dirección: letras, números, espacios, puntos, comas, guiones, barra y apóstrofe."""
    if not valor:
        return
    if not re.fullmatch(r"[A-Za-zÁÉÍÓÚáéíóúÑñÜü0-9 .,\-/']+", valor.strip()):
        raise ValidationError('La dirección contiene caracteres no permitidos.')


def validar_telefono(valor):
    """Teléfono chileno: móvil 9XXXXXXXX o fijo, con +56 opcional y separadores."""
    if not valor:
        return
    limpio = re.sub(r'[\s().-]', '', valor)
    if not re.fullmatch(r'(\+?56)?(9\d{8}|[2-8]\d{7,8})', limpio):
        raise ValidationError('Ingrese un teléfono válido (ej: +56912345678 o 912345678).')


def validar_correo(valor):
    """Correo con formato real: parte local alfanumérica y dominio con TLD."""
    if not valor:
        return
    if not re.fullmatch(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', valor.strip()):
        raise ValidationError('Ingrese un correo electrónico válido (ej: nombre@dominio.cl).')
