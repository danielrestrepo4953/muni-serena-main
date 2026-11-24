"""Cifrado reversible de datos sensibles (Fernet) e índice ciego para búsquedas.

La clave sale de FIELD_ENCRYPTION_KEY. En producción es obligatoria; en desarrollo
puede derivarse de SECRET_KEY. Los valores cifrados llevan el prefijo de versión
``v1:`` para permitir una rotación de clave segura (ver el comando de gestión
``rotar_clave_cifrado``).
"""

import base64
import hashlib
import hmac
import os

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from cryptography.fernet import Fernet, InvalidToken

VERSION = 'v1'
PREFIJO = f'{VERSION}:'


def _material():
    key = os.getenv('FIELD_ENCRYPTION_KEY')
    if not key:
        if not settings.DEV_MODE:
            raise ImproperlyConfigured(
                'Configura FIELD_ENCRYPTION_KEY en el .env de producción para cifrar datos sensibles.'
            )
        key = settings.SECRET_KEY
    return key


def _fernet(raw=None):
    raw = raw if raw is not None else _material()
    try:
        return Fernet(raw.encode())
    except (ValueError, TypeError):
        clave = base64.urlsafe_b64encode(
            hashlib.sha256(('sgr::field::' + raw).encode()).digest()
        )
        return Fernet(clave)


def encriptar_con_clave(valor, raw):
    if valor is None or valor == '':
        return valor
    return PREFIJO + _fernet(raw).encrypt(str(valor).encode()).decode()


def desencriptar_con_clave(valor, raw):
    if valor is None or valor == '':
        return valor
    texto = str(valor)
    if texto.startswith(PREFIJO):
        return _fernet(raw).decrypt(texto[len(PREFIJO):].encode()).decode()
    return _fernet(raw).decrypt(texto.encode()).decode()


def encriptar(valor):
    if valor is None or valor == '':
        return valor
    return PREFIJO + _fernet().encrypt(str(valor).encode()).decode()


def desencriptar(valor):
    if valor is None or valor == '':
        return valor
    texto = str(valor)
    if texto.startswith(PREFIJO):
        return _fernet().decrypt(texto[len(PREFIJO):].encode()).decode()
    # Retrocompatibilidad: tokens Fernet legados sin prefijo de versión.
    return _fernet().decrypt(texto.encode()).decode()


def esta_encriptado(valor):
    if not valor:
        return False
    texto = str(valor)
    try:
        if texto.startswith(PREFIJO):
            _fernet().decrypt(texto[len(PREFIJO):].encode())
        else:
            _fernet().decrypt(texto.encode())
        return True
    except Exception:
        return False


def indice_ciego_con_clave(valor, raw):
    if valor is None or valor == '':
        return None
    clave = hashlib.sha256(('sgr::idx::' + raw).encode()).digest()
    return hmac.new(clave, str(valor).strip().lower().encode(), hashlib.sha256).hexdigest()


def indice_ciego(valor):
    return indice_ciego_con_clave(valor, _material())


def huella_rut(valor):
    """Índice ciego del RUT normalizado (sin puntos, guiones ni espacios).

    Así "12.345.678-5" y "12345678-5" producen la misma huella y la unicidad
    no depende del formato con que se escriba.
    """
    return huella_rut_con_clave(valor, _material())


def huella_rut_con_clave(valor, raw):
    if valor is None:
        return None
    return indice_ciego_con_clave(normalizar_rut(valor), raw)


def normalizar_rut(valor):
    """Normaliza un RUT para búsquedas ignorando puntos, guiones y espacios."""
    return ''.join(caracter for caracter in str(valor or '').upper() if caracter.isalnum())


def huella_prefijo_rut_con_clave(prefijo, raw):
    """Hash ciego de un prefijo RUT, separado criptográficamente de otros índices."""
    prefijo_normalizado = normalizar_rut(prefijo)
    if len(prefijo_normalizado) < 3:
        return None
    clave = hashlib.sha256(('sgr::rut-prefix::' + raw).encode()).digest()
    return hmac.new(clave, prefijo_normalizado.encode(), hashlib.sha256).hexdigest()


def huellas_prefijos_rut_con_clave(rut, raw, longitud_minima=3):
    """Devuelve (longitud, hash ciego) para cada prefijo utilizable del RUT."""
    normalizado = normalizar_rut(rut)
    return [
        (longitud, huella_prefijo_rut_con_clave(normalizado[:longitud], raw))
        for longitud in range(max(3, longitud_minima), len(normalizado) + 1)
    ]


def huella_prefijo_rut(prefijo):
    return huella_prefijo_rut_con_clave(prefijo, _material())


def huellas_prefijos_rut(rut, longitud_minima=3):
    return huellas_prefijos_rut_con_clave(rut, _material(), longitud_minima)

