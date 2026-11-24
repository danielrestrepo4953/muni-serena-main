"""Middleware que reescribe REMOTE_ADDR con la IP real del cliente.

Apache actúa como proxy inverso hacia Gunicorn (127.0.0.1:8000), por lo que
REMOTE_ADDR siempre es 127.0.0.1. Sin este ajuste, el bloqueo por intentos de
login usaría la IP del proxy y bloquearía a todos los usuarios a la vez.

SEGURIDAD: el primer valor de X-Forwarded-For lo controla el cliente. Se usa el
último salto, que es el que agrega el proxy confiable (Apache). Si el último
valor no es una IP válida, se ignora la cabecera y se conserva REMOTE_ADDR.
"""

from ipaddress import ip_address

from django.conf import settings


def _proxy_confiable(remote_addr):
    proxies = getattr(settings, 'TRUSTED_PROXY_IPS', ('127.0.0.1', '::1'))
    return remote_addr in proxies


def _ip_valida(valor):
    try:
        return str(ip_address(str(valor).strip()))
    except (TypeError, ValueError):
        return None


class XForwardedForMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        remote_addr = request.META.get('REMOTE_ADDR', '')
        if not _proxy_confiable(remote_addr):
            return self.get_response(request)

        forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
        if not forwarded:
            return self.get_response(request)

        # Apache/mod_proxy agrega la IP real al final de la cadena. Nunca se
        # confía en el primer valor porque puede venir manipulado por el cliente.
        ultimo_salto = forwarded.split(',')[-1].strip()
        client_ip = _ip_valida(ultimo_salto)
        if client_ip:
            request.META['REMOTE_ADDR'] = client_ip
        return self.get_response(request)
