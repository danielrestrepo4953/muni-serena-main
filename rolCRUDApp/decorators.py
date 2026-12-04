from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from .models import UserRole, permiso
from .permisos import permiso_de_administracion


def user_has_role_permission(user, permission_code):
    if user.is_superuser:
        return True

    if not user.is_authenticated:
        return False

    allowed_codes = [permission_code]
    administracion = permiso_de_administracion(permission_code)
    if administracion and permiso.objects.filter(codigo=permission_code, activo=True).exists():
        allowed_codes.append(administracion)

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