import secrets


def generar_codigo(prefijo):
    """Código corto y único-legible para catálogos (ej. DEL-9F3A2B01).

    Se usa como 'código' visible de delegaciones, tipos/sub atenciones e ítems.
    El prefijo identifica el catálogo y los 8 hex aleatorios evitan colisiones.
    """
    return f'{prefijo}-{secrets.token_hex(4).upper()}'
