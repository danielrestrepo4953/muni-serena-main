from django.db import models

from sgr_project.crypto import desencriptar, encriptar, esta_encriptado


class _CampoEncriptadoMixin:
    def from_db_value(self, value, expression, connection):
        if value is None or value == '':
            return value
        try:
            return desencriptar(value)
        except Exception:
            # Dato legado escrito en texto plano o token de otra clave:
            # se devuelve tal cual para no romper listados y búsquedas.
            return value

    def to_python(self, value):
        if value is None or value == '':
            return value
        return desencriptar(value) if esta_encriptado(value) else value

    def get_prep_value(self, value):
        if value is None or value == '':
            return value
        return value if esta_encriptado(value) else encriptar(value)


class EncryptedCharField(_CampoEncriptadoMixin, models.CharField):
    """CharField cuyo contenido se guarda cifrado y se lee descifrado."""


class EncryptedTextField(_CampoEncriptadoMixin, models.TextField):
    """TextField cuyo contenido se guarda cifrado y se lee descifrado."""
