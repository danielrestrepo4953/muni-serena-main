from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.db.models.signals import pre_save
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import SecurityProfile
from auditoriaApp.services import registrar_evento
from .security import login_bloqueado, registrar_login_fallido


@receiver(post_save, sender=get_user_model())
def create_security_profile(sender, instance, created, **kwargs):
    if created:
        SecurityProfile.objects.get_or_create(user=instance)


@receiver(pre_save, sender=get_user_model())
def capture_old_password(sender, instance, **kwargs):
    if instance.pk:
        instance._sgr_old_password = sender._base_manager.filter(pk=instance.pk).values_list(
            'password', flat=True,
        ).first()
    else:
        instance._sgr_old_password = None


@receiver(post_save, sender=get_user_model())
def audit_password_change(sender, instance, created, **kwargs):
    old_password = getattr(instance, '_sgr_old_password', None)
    if not created and old_password and old_password != instance.password:
        from auditoriaApp.context import current_request

        registrar_evento('Contraseña actualizada', request=current_request.get(), user=instance)


@receiver(user_logged_in)
def audit_login_success(sender, request, user, **kwargs):
    registrar_evento('Login exitoso', request=request, user=user)


@receiver(user_logged_out)
def audit_logout(sender, request, user, **kwargs):
    registrar_evento('Logout', request=request, user=user)


@receiver(user_login_failed)
def audit_login_failure(sender, credentials, request, **kwargs):
    if request is None:
        return
    username = credentials.get('username', '')
    ip_address = request.META.get('REMOTE_ADDR')
    if request.path_info.rstrip('/') == '/login':
        registrar_evento('Login fallido', request=request, actor_name=username or 'no identificado')
        return
    if login_bloqueado(username, ip_address):
        registrar_evento('Login bloqueado por intentos', request=request, actor_name=username or 'no identificado')
        return
    registrar_login_fallido(username, ip_address)
    registrar_evento('Login fallido', request=request, actor_name=username or 'no identificado')