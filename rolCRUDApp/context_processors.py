from .models import UserRole
from .permisos import MODULO_CLAVES

MODULES = set(MODULO_CLAVES)

CAPACIDADES = (
    'valida_evidencias', 'abrir_periodos', 'consultar_auditoria',
    'reasigna_compromisos', 'gestiona_trimestres',
)


def _es_vision_global(user):
    from loginApp.security import es_vision_global

    return es_vision_global(user)


def _delegacion_activa(request):
    from loginApp.security import delegacion_activa_de

    return delegacion_activa_de(request)


def navigation_modules(request):
    user = request.user
    if not user.is_authenticated:
        return {'nav_modules': set(), 'nav_actions': {}, 'nav_caps': set(), 'security_email_verified': False}
    profile = getattr(user, 'security_profile', None)
    email_verified = bool(profile and profile.correo_verificado)
    if not email_verified:
        return {'nav_modules': set(), 'nav_actions': {}, 'nav_caps': set(), 'security_email_verified': False}
    if user.is_superuser:
        return {
            'nav_modules': MODULES,
            'nav_actions': {module: {'view', 'create', 'edit', 'delete', 'manage'} for module in MODULES},
            'nav_caps': set(CAPACIDADES),
            'security_email_verified': True,
        }

    permission_codes = UserRole.objects.filter(
        user=user,
        rol__estado=True,
        rol__asignaciones_permisos__activo=True,
        rol__asignaciones_permisos__permiso__activo=True,
    ).values_list('rol__asignaciones_permisos__permiso__codigo', flat=True).distinct()

    nav_actions = {}
    for code in permission_codes:
        resource, action = code.rsplit('.', 1)
        actions = nav_actions.setdefault(resource, set())
        actions.add(action)
        if action == 'manage':
            actions.update({'view', 'create', 'edit', 'delete'})

    nav_caps = set()
    for capacidad in CAPACIDADES:
        if UserRole.objects.filter(user=user, rol__estado=True, **{f'rol__{capacidad}': True}).exists():
            nav_caps.add(capacidad)

    modules = {module for module, actions in nav_actions.items() if 'view' in actions}
    if not _es_vision_global(user):
        delegacion = _delegacion_activa(request)
        habilitados = set(delegacion.modulos or []) if delegacion is not None else set()
        if habilitados:
            modules = modules & habilitados

    return {
        'nav_modules': modules,
        'nav_actions': nav_actions,
        'nav_caps': nav_caps,
        'security_email_verified': True,
    }
