import uuid

from django.utils import timezone

from .models import RegistroAuditoria


def registrar_evento(
    evento, request=None, user=None, identificador_objetivo='', actor_name=None,
    valor_antiguo='', valor_nuevo='',
):
    if user is None and request is not None and request.user.is_authenticated:
        user = request.user
    ahora = timezone.localtime()
    usuario = user.get_username() if user and user.is_authenticated else actor_name or 'sistema'
    ip = request.META.get('REMOTE_ADDR') if request is not None else None
    objetivo = f' [{identificador_objetivo}]' if identificador_objetivo else ''

    return RegistroAuditoria.objects.create(
        fecha=ahora.date(),
        hora=ahora.time().replace(tzinfo=None),
        usuario=usuario[:80],
        evento=f'{evento}{objetivo}'[:150],
        identificador=f'SEC-{uuid.uuid4().hex[:32]}',
        ip=ip or None,
        valor_antiguo=(valor_antiguo or '')[:200],
        valor_nuevo=(valor_nuevo or '')[:200],
    )