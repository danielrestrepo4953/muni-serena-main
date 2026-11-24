"""Token seguro para el enlace de recuperación de contraseña.

Extiende el generador de Django con un *salt* propio y agrega el estado de la
cuenta al hash, de modo que el enlace queda inválido apenas se usa (al reactivar
la cuenta) o cuando cambia la contraseña. La vigencia se controla con
`PASSWORD_RESET_TIMEOUT` en settings.
"""

from django.contrib.auth.tokens import PasswordResetTokenGenerator


class RecoveryTokenGenerator(PasswordResetTokenGenerator):
    key_salt = 'loginApp.tokens.RecoveryTokenGenerator'

    def _make_hash_value(self, user, timestamp):
        # password e is_active cambian al usarse el enlace -> token de un solo uso.
        return f'{user.pk}{timestamp}{user.password}{user.is_active}'


token_generator = RecoveryTokenGenerator()
