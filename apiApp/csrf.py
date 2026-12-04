from django.http import JsonResponse
from django.views.csrf import csrf_failure


def fallo_csrf(request, reason=''):
    if request.path_info.startswith('/api/tubo/'):
        return JsonResponse({'ok': False, 'error': 'csrf_failed'}, status=403)
    return csrf_failure(request, reason=reason)
