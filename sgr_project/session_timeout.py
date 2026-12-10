"""Cierre automático de sesión por inactividad (ISO 27001 / OWASP).

El middleware se ejecuta después de AuthenticationMiddleware y antes de las
vistas. Si la cuenta está autenticada y transcurrió SESSION_IDLE_TIMEOUT sin
actividad, se destruye la sesión y se redirige al login. Las peticiones AJAX y
la API reciben 401 JSON para que el cliente pueda reaccionar.
"""

import time
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.sessions.middleware import SessionMiddleware
from django.http import JsonResponse
from django.shortcuts import redirect, resolve_url
from django.utils.cache import patch_vary_headers


class SessionMiddlewareConConsulta(SessionMiddleware):
    def process_response(self, request, response):
        # Una lectura de vigencia no debe guardar una copia anterior de la sesión.
        if getattr(request, 'consulta_vigencia_sesion', False) and not request.session.modified:
            patch_vary_headers(response, ('Cookie',))
            return response
        return super().process_response(request, response)


class SessionIdleTimeoutMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            ahora = time.time()
            ultima_actividad = request.session.get('last_activity')
            limite = getattr(settings, 'SESSION_IDLE_TIMEOUT', 600)

            if ultima_actividad is not None:
                try:
                    inactivo = ahora - float(ultima_actividad)
                except (TypeError, ValueError):
                    ultima_actividad = None
                    inactivo = 0
                if inactivo >= limite:
                    logout(request)
                    if (
                        request.path.startswith('/api/')
                        or request.headers.get('X-Requested-With') == 'XMLHttpRequest'
                    ):
                        return JsonResponse(
                            {'ok': False, 'error': 'session_expired'},
                            status=401,
                        )
                    minutos = max(1, int(limite // 60))
                    destino = resolve_url(settings.LOGIN_URL)
                    parametros = urlencode({
                        'next': request.get_full_path(),
                        'inactividad': '1',
                        'minutos': minutos,
                    })
                    return redirect(f'{destino}?{parametros}')

            consulta_estado = (
                request.method == 'GET'
                and request.path == resolve_url('mantener_sesion')
                and request.GET.get('estado') == '1'
            )
            if not consulta_estado or ultima_actividad is None:
                request.session['last_activity'] = ahora
            else:
                request.consulta_vigencia_sesion = True

        return self.get_response(request)
