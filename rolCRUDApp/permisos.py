from .models import RolPermiso, UserRole, permiso, rol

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


CAPACIDADES_WEB = (
    'valida_evidencias', 'abrir_periodos', 'consultar_auditoria', 'reasigna_compromisos',
)
PERMISOS_RESERVADOS = frozenset({
    'movil.vista_global', 'movil.evidencias_vision_global', 'movil.evidencias_verificar_global',
    'movil.vision_global', 'movil.adjuntar_global', 'movil.actividades_vision_global', 'acceso.vision_global', 'acceso.elegir_delegacion_vecinos', 'agenda.manage', 'agenda.manage_all', 'roles.create', 'roles.edit', 'roles.delete', 'roles.manage',
})


def asignaciones_vision_global(usuario_id):
    roles_globales = RolPermiso.objects.filter(
        activo=True, permiso__activo=True, permiso__codigo='acceso.vision_global',
    ).values('rol_id')
    return UserRole.objects.filter(user_id=usuario_id, rol__estado=True, rol_id__in=roles_globales)


def permiso_de_administracion(codigo):
    modulo, accion = codigo.rsplit('.', 1)
    if modulo in ('movil', 'acceso') or accion == 'manage' or codigo == 'social.editar_etapas_ajenas':
        return None
    return f'{modulo}.manage'


def _expandir(codigos):
    expandidos = set(codigos)
    administracion = {codigo for codigo in expandidos if codigo.endswith('.manage')}
    if administracion:
        candidatos = permiso.objects.filter(activo=True).values_list('codigo', flat=True)
        expandidos.update(codigo for codigo in candidatos if permiso_de_administracion(codigo) in administracion)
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
    candidatos = rol.objects.filter(estado=True).exclude(tipo_rol='admin')
    pks = [
        candidato.pk for candidato in candidatos
        if _puede_conceder(actor, candidato, propios, permitir_alcance_inferior=True)
    ]
    return candidatos.filter(pk__in=pks)


def permisos_asignables(actor):
    activos = permiso.objects.filter(activo=True).exclude(modulo_legado())
    if actor is None:
        return activos.none()
    if actor.is_superuser:
        return activos
    return activos.filter(codigo__in=permisos_de_usuario(actor) - PERMISOS_RESERVADOS)


def modulo_legado():
    from django.db.models import Q

    return Q(codigo__startswith='atenciones.') | Q(codigo__startswith='calendario.')


def _puede_conceder(actor, objetivo, propios, *, permitir_alcance_inferior=False):
    codigos = permisos_de_rol(objetivo)
    if objetivo.tipo_rol == 'admin' or codigos & PERMISOS_RESERVADOS:
        return False
    if permitir_alcance_inferior and 'agenda.manage_all' in propios:
        propios = propios | {'agenda.manage_own', 'agenda.manage_delegation'}
    codigos = {codigo for codigo in codigos if not codigo.startswith(('atenciones.', 'calendario.'))}
    if not codigos <= propios:
        return False
    capacidades = [capacidad for capacidad in CAPACIDADES_WEB if getattr(objetivo, capacidad)]
    if not capacidades:
        return True
    disponibles = UserRole.objects.filter(user=actor, rol__estado=True).values_list(
        *(f'rol__{capacidad}' for capacidad in capacidades),
    )
    filas = list(disponibles)
    return bool(filas) and all(map(any, zip(*filas)))


def puede_gestionar_rol(actor, rol_obj):
    if actor.is_superuser:
        return True
    return not rol_obj.funcion_institucional and _puede_conceder(actor, rol_obj, permisos_de_usuario(actor))


def actor_tiene_rol(actor, rol_obj):
    return UserRole.objects.filter(user=actor, rol=rol_obj).exists()
