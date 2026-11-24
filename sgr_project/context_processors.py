from django.conf import settings


def session_idle(request):
    segundos = int(getattr(settings, 'SESSION_IDLE_TIMEOUT', 600) or 600)
    return {'session_idle_minutes': max(1, segundos // 60)}
