import logging
import sys

from django.contrib.auth.decorators import login_not_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render

logger = logging.getLogger('django.request')


@login_not_required
def security_txt(request):
    contenido = (
        'Contact: mailto:sgr.laserena.2026@gmail.com\n'
        'Expires: 2027-11-21T00:00:00.000Z\n'
        'Preferred-Languages: es\n'
        'Canonical: https://34.232.97.236.sslip.io/.well-known/security.txt\n'
    )
    return HttpResponse(contenido, content_type='text/plain; charset=utf-8')


@login_not_required
def robots_txt(request):
    return HttpResponse(
        'User-agent: *\nDisallow: /\n',
        content_type='text/plain; charset=utf-8',
    )


def error_403(request, exception=None):
    # Peticiones del modal/fetch: se responde JSON para mostrar una alerta en
    # pantalla en vez de inyectar la página 403 dentro del modal.
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        mensaje = str(exception) if exception else 'No tienes permisos para realizar esta acción.'
        return JsonResponse({'error': mensaje}, status=403)
    return render(request, '403.html', status=403)


def error_404(request, exception=None):
    return render(request, '404.html', status=404)


def error_500(request):
    logger.error('Error interno del servidor (500).', exc_info=sys.exc_info())
    return render(request, '500.html', status=500)