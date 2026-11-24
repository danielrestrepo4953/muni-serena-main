def nombre_de_usuario(user):
    """Nombre para mostrar del perfil con el que se ingresó (o su usuario)."""
    if user is None or not getattr(user, 'is_authenticated', False):
        return ''
    return (user.get_full_name() or '').strip() or user.get_username()
