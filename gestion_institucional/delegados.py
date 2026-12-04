from django.core.exceptions import ValidationError

from .models import Delegacion


def validar_titular(delegacion, cuenta_id):
    if delegacion and delegacion.delegado_id not in (None, cuenta_id):
        raise ValidationError('Esta delegación ya tiene un delegado. Retira al titular antes de asignar otro.')


def actualizar_titular(cuenta, delegacion):
    """Actualiza la relación oficial bajo los bloqueos del guardado de la cuenta."""
    Delegacion.objects.filter(delegado=cuenta).exclude(
        pk=delegacion.pk if delegacion else None,
    ).update(delegado=None, encargado='')
    if delegacion:
        delegacion.delegado = cuenta
        delegacion.encargado = cuenta.get_full_name() or cuenta.get_username()
        delegacion.save(update_fields=['delegado', 'encargado'])


def validar_delegados_legacy(delegacion, cuenta_id):
    from rolCRUDApp.models import UserRole

    validar_titular(delegacion, cuenta_id)
    if delegacion and delegacion.delegado_id is None and UserRole.objects.filter(
        user__is_active=True, user__security_profile__delegacion=delegacion,
        rol__estado=True, rol__funcion_institucional='delegado',
    ).exclude(user_id=cuenta_id).exists():
        raise ValidationError('Hay otra cuenta con rol Delegado en esta delegación. Revisa el nombramiento oficial.')
