from datetime import timedelta
from smtplib import SMTPException

from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect
from django.utils import timezone

from .models import SecurityProfile
from .security import emitir_codigo, obtener_perfil

# Vistas que sí se permiten mientras la cuenta debe cambiar su contraseña.
CAMBIO_CONTRASENA_PERMITIDO = {
    'cambio_obligatorio',
    'iniciar_cambio_contrasena',
    'confirmar_cambio_contrasena',
    'logout_view',
}


class VerifiedAccountMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if not request.user.is_authenticated:
            return None
        if getattr(view_func, 'login_required', True) is False:
            return None
        profile = obtener_perfil(request.user)
        if not profile.correo_verificado:
            if not request.user.email:
                logout(request)
                messages.error(request, 'Tu cuenta no tiene correo registrado para verificar. Contacta a la administración.')
                return redirect('login')
            request.session['pending_email'] = request.user.email
            code_is_stale = (
                not profile.fecha_codigo
                or profile.tipo_codigo != SecurityProfile.PURPOSE_VERIFY
                or timezone.now() - profile.fecha_codigo >= timedelta(minutes=15)
            )
            if request.user.email and code_is_stale:
                try:
                    emitir_codigo(request.user, SecurityProfile.PURPOSE_VERIFY, request=request)
                    messages.info(request, 'Debes verificar tu correo antes de continuar. Te enviamos un código.')
                except (OSError, SMTPException):
                    messages.error(request, 'Debes verificar tu correo. No fue posible enviar el código; intenta más tarde.')
            return redirect('verificar_correo')

        if profile.debe_cambiar_contrasena:
            nombre = getattr(view_func, '__name__', '')
            if nombre not in CAMBIO_CONTRASENA_PERMITIDO:
                messages.warning(request, 'Por seguridad, define tu nueva contraseña antes de continuar.')
                return redirect('cambio_obligatorio')
        return None