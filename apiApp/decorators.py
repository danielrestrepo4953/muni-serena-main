from functools import wraps
from urllib.parse import urlsplit

from django.http import JsonResponse

from loginApp.security import obtener_perfil
from rolCRUDApp.decorators import user_has_role_permission


from .permisos_alcance import VISTA_GLOBAL_MOVIL
from .permisos_tubo import PERMISOS_TUBO
from .permisos_actividades import ESCRITURAS
from . import permisos_desempeno, permisos_verificacion


PERMISOS_MOVILES = frozenset({
    'movil.tubo', 'movil.social', 'movil.subir_evidencias', 'movil.validar_evidencias',
    'movil.adjuntar_global', 'movil.vision_global', VISTA_GLOBAL_MOVIL,
    permisos_verificacion.CONSULTAR, permisos_verificacion.VERIFICAR,
    permisos_verificacion.VISION_GLOBAL, permisos_verificacion.VERIFICAR_GLOBAL,
    'movil.actividades', 'movil.actividades_vision_global', permisos_desempeno.CONSULTAR,
} | {f'movil.tubo_{accion}' for accion in PERMISOS_TUBO}
  | {f'movil.actividades_{accion}' for accion in ESCRITURAS})


def _mismo_origen(request, valor):
    try:
        parsed = urlsplit(valor)
        esperado = urlsplit(f'{request.scheme}://{request.get_host()}')
        return (
            parsed.scheme.lower() == esperado.scheme.lower()
            and parsed.hostname == esperado.hostname
            and (parsed.port or None) == (esperado.port or None)
        )
    except (TypeError, ValueError):
        return False


def api_json_required(view_func):
    """Exige JSON y bloquea peticiones cross-origin de navegador.

    Los clientes nativos (Android) no envían Origin/Referer y siguen funcionando.
    Un formulario cross-site no puede usar application/json sin preflight CORS,
    y un fetch cross-site con JSON no recibe permiso CORS.
    """

    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if (request.content_type or '').split(';', 1)[0].strip().lower() != 'application/json':
            return JsonResponse({'ok': False, 'error': 'json_required'}, status=415)

        origin = request.headers.get('Origin')
        referer = request.headers.get('Referer')
        if origin:
            if origin == 'null' or not _mismo_origen(request, origin):
                return JsonResponse({'ok': False, 'error': 'origin_not_allowed'}, status=403)
        elif referer and not _mismo_origen(request, referer):
            return JsonResponse({'ok': False, 'error': 'origin_not_allowed'}, status=403)

        response = view_func(request, *args, **kwargs)
        if hasattr(response, '__setitem__'):
            response['Vary'] = 'Origin'
        return response

    return wrapped


def api_login_required(view_func):
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({'ok': False, 'error': 'authentication_required'}, status=401)
        if not obtener_perfil(request.user).correo_verificado:
            return JsonResponse({'ok': False, 'error': 'email_not_verified'}, status=403)
        return view_func(request, *args, **kwargs)

    wrapped.login_required = False
    return wrapped


def api_permission_required(code):
    def decorator(view_func):
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            if not user_has_role_permission(request.user, code):
                return JsonResponse({'ok': False, 'error': 'permission_denied'}, status=403)
            return view_func(request, *args, **kwargs)

        return wrapped

    return decorator
