from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

from .models import SecurityProfile
from .security import login_bloqueado, resolver_usuario

UserModel = get_user_model()


class VerifiedModelBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        # Permite ingresar con username o correo (se normaliza al username canónico).
        if username:
            username = resolver_usuario(username)
        if request is not None and username and login_bloqueado(
            username,
            request.META.get('REMOTE_ADDR'),
        ):
            return None
        user = super().authenticate(request, username=username, password=password, **kwargs)
        if user is None:
            return None
        profile, _ = SecurityProfile.objects.get_or_create(user=user)
        return user if profile.correo_verificado else None
