import logging
import re

_PATRONES_SENSIBLES = [
    re.compile(
        r'(?i)(password|passwd|pwd|contraseña|clave|secret|token|api[_-]?key|authorization|csrfmiddlewaretoken)\b\s*[=:]\s*\S+'
    ),
    re.compile(r'(?i)\b(otp|codigo|código|verification[_-]?code)\b\s*[=:]\s*\d{4,8}'),
    re.compile(r'\b\d{1,2}\.\d{3}\.\d{3}-[0-9kK]\b'),
    re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'),
]


class RedactFilter(logging.Filter):
    """Elimina claves, contraseñas, RUT y correos de los mensajes de log."""

    def filter(self, record):
        try:
            mensaje = record.getMessage()
        except Exception:
            return True
        for patron in _PATRONES_SENSIBLES:
            mensaje = patron.sub('***', mensaje)
        record.msg = mensaje
        record.args = ()
        return True
