from .models import UserRole, permiso, rol

ACCIONES = ['view', 'create', 'edit', 'delete', 'manage']

# Registro único de los módulos del sistema (clave -> etiqueta visible).
# Lo usan el sidebar (context processor), el CRUD de roles y el CRUD de delegaciones.
MODULOS_DISPONIBLES = [
    ('delegaciones', 'Delegaciones'),
    ('desempeno', 'Desempeño'),
    ('actividades', 'Registro de Actividades'),
    ('agenda', 'Tubo'),
    ('social', 'Atención social'),
    ('evidencias', 'Evidencias'),
    ('metas', 'Metas'),
    ('auditoria', 'Auditoría'),
    ('resumen', 'Resumen alcalde'),
    ('usuarios', 'Usuarios'),
    ('roles', 'Roles'),
    ('catalogos', 'Catálogos'),
    ('atenciones', 'Ingreso de atención'),
    ('vecinos', 'Vecinos'),
    ('juntas', 'Juntas vecinales'),
    ('reportes', 'Reportes'),
    ('cartas', 'Tubo de cartas'),
    ('calendario', 'Calendario trimestral'),
    ('calificaciones', 'Calificaciones tributarias'),
]

MODULO_CLAVES = [clave for clave, _ in MODULOS_DISPONIBLES]
MODULO_ETIQUETAS = dict(MODULOS_DISPONIBLES)


def _expandir(codigos):
    expandidos = set(codigos)
    for codigo in codigos:
        if codigo.endswith('.manage'):
            modulo = codigo.rsplit('.', 1)[0]
            expandidos.update(f'{modulo}.{accion}' for accion in ACCIONES)
            if modulo == 'desempeno':
                expandidos.add('desempeno.adjust')
    return expandidos


def permisos_de_usuario(user):
    """Códigos de permiso efectivos del usuario (None = superusuario, todos)."""
    if user.is_superuser:
        return None
    codigos = UserRole.objects.filter(
        user=user,
        rol__estado=True,
        rol__asignaciones_permisos__activo=True,
        rol__asignaciones_permisos__permiso__activo=True,
    ).values_list('rol__asignaciones_permisos__permiso__codigo', flat=True)
    return _expandir(codigos)


def permisos_de_rol(rol_obj):
    codigos = rol_obj.asignaciones_permisos.filter(
        activo=True,
        permiso__activo=True,
    ).values_list('permiso__codigo', flat=True)
    return _expandir(codigos)


def roles_asignables(actor):
    """Roles (queryset) que el actor puede asignar a una cuenta sin escalar privilegios."""
    if actor.is_superuser:
        return rol.objects.filter(estado=True)
    propios = permisos_de_usuario(actor)
    if 'agenda.manage_all' in propios:
        propios.update({'agenda.manage_own', 'agenda.manage_delegation'})
    pks = []
    for r in rol.objects.filter(estado=True).prefetch_related('asignaciones_permisos__permiso'):
        if permisos_de_rol(r) <= propios:
            pks.append(r.pk)
    return rol.objects.filter(pk__in=pks, estado=True)


def permisos_asignables(actor):
    """Permisos (queryset) que el actor puede otorgar a un rol."""
    if actor.is_superuser:
        return permiso.objects.filter(activo=True)
    return permiso.objects.filter(codigo__in=permisos_de_usuario(actor), activo=True)


def puede_gestionar_rol(actor, rol_obj):
    """True si el actor puede editar/eliminar/cambiar estado de rol_obj sin escalar."""
    if actor.is_superuser:
        return True
    propios = permisos_de_usuario(actor)
    if propios is None:
        return True
    return permisos_de_rol(rol_obj) <= propios


def actor_tiene_rol(actor, rol_obj):
    return UserRole.objects.filter(user=actor, rol=rol_obj).exists()
