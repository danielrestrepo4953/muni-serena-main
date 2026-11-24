from django.conf import settings
from django.http import HttpResponseNotFound


class AdminAccessMiddleware:
    """Oculta Django Admin salvo que esté habilitado y la IP esté autorizada.

    En producción ENABLE_DJANGO_ADMIN es False por defecto, por lo que /admin/
    responde 404. Si se habilita, ADMIN_ALLOWED_IPS limita el acceso (por
    defecto solo loopback). El middleware XForwardedForMiddleware se ejecuta
    antes y deja en REMOTE_ADDR la IP real del cliente cuando la petición viene
    del proxy local.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == '/admin' or request.path.startswith('/admin/'):
            if not getattr(settings, 'ENABLE_DJANGO_ADMIN', False):
                return HttpResponseNotFound()
            allowed = tuple(getattr(settings, 'ADMIN_ALLOWED_IPS', ()) or ())
            if allowed and request.META.get('REMOTE_ADDR') not in allowed:
                return HttpResponseNotFound()
        return self.get_response(request)
