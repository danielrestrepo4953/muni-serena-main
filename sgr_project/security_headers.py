"""Cabeceras de seguridad y políticas de caché para contenido sensible."""

import secrets

from django.conf import settings


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Nonce por request para scripts/estilos inline. Las plantillas lo
        # referencian con {{ request.csp_nonce }}.
        nonce = secrets.token_urlsafe(16)
        request.csp_nonce = nonce
        response = self.get_response(request)
        response['Permissions-Policy'] = (
            'geolocation=(), camera=(), microphone=(), payment=(), usb=(), '
            'magnetometer=(), gyroscope=(), accelerometer=()'
        )
        csp = (
            "default-src 'self'; "
            f"script-src 'self' 'nonce-{nonce}'; "
            f"style-src 'self' 'nonce-{nonce}'; "
            "img-src 'self' data: https://server.arcgisonline.com "
            "https://services.arcgisonline.com https://flag-gimn.ru; "
            "font-src 'self' data:; "
            "connect-src 'self'; "
            "object-src 'none'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'"
        )
        if getattr(settings, 'PRODUCCION_SEGURA', False):
            csp += "; upgrade-insecure-requests"
        response['Content-Security-Policy'] = csp

        content_type = response.get('Content-Type', '')
        if content_type.startswith('text/html') or request.path.startswith('/api/'):
            response['Cache-Control'] = 'no-store, no-cache, must-revalidate, private'
            response['Pragma'] = 'no-cache'
            response['Expires'] = '0'

        return response
