from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from .models import UserRole


def user_has_role_permission(user, permission_code):
    if user.is_superuser:
        return True

    resource, action = permission_code.rsplit('.', 1)
    allowed_codes = [permission_code]
    if action != 'manage':
        allowed_codes.append(f'{resource}.manage')

    return UserRole.objects.filter(
        user=user,
        rol__estado=True,
        rol__asignaciones_permisos__activo=True,
        rol__asignaciones_permisos__permiso__codigo__in=allowed_codes,
        rol__asignaciones_permisos__permiso__activo=True,
    ).exists()


def role_permission_required(permission_code):
    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(request, *args, **kwargs):
            if not user_has_role_permission(request.user, permission_code):
                raise PermissionDenied('No tienes permiso para realizar esta acción.')
            return view_func(request, *args, **kwargs)

        return wrapped

    return decorator


def user_has_capability(user, capability):
    if user.is_superuser:
        return True
    return UserRole.objects.filter(
        user=user,
        rol__estado=True,
        **{f'rol__{capability}': True},
    ).exists()


def capability_required(capability):
    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(request, *args, **kwargs):
            if not user_has_capability(request.user, capability):
                raise PermissionDenied('Tu rol no tiene la capacidad requerida para esta acción.')
            return view_func(request, *args, **kwargs)

        return wrapped

    return decorator