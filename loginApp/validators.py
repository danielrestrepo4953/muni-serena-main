import re

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _


class PasswordComplexityValidator:
    def validate(self, password, user=None):
        requirements = (
            (r'[A-Z]', 'una letra mayúscula'),
            (r'[a-z]', 'una letra minúscula'),
            (r'\d', 'un número'),
            (r'[^A-Za-z0-9]', 'un carácter especial'),
        )
        missing = [label for pattern, label in requirements if not re.search(pattern, password)]
        if missing:
            raise ValidationError(
                _('La contraseña debe incluir %(requirements)s.'),
                code='password_complexity',
                params={'requirements': ', '.join(missing)},
            )

    def get_help_text(self):
        return _('Usa al menos 12 caracteres e incluye mayúsculas, minúsculas, números y caracteres especiales.')