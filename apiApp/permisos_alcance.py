from rolCRUDApp.decorators import user_has_role_permission


VISTA_GLOBAL_MOVIL = 'movil.vista_global'


def puede_leer_global(user, permiso_especifico):
    return (
        user_has_role_permission(user, permiso_especifico)
        or user_has_role_permission(user, VISTA_GLOBAL_MOVIL)
    )
