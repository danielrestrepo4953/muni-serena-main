import base64
import io
import json
import math
import secrets
import time
from datetime import datetime, timedelta
from smtplib import SMTPException

import pyotp
import qrcode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login as auth_login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_not_required, login_required
from django.contrib.auth.forms import AuthenticationForm
from django.core.mail import BadHeaderError
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from auditoriaApp.services import registrar_evento
from rolCRUDApp.decorators import role_permission_required
from rolCRUDApp.models import UserRole
from .forms import (
    ChangePasswordFinishForm,
    ChangePasswordStartForm,
    EmailForm,
    OTPForm,
    RegistrationForm,
    SecureSetPasswordForm,
)
from .models import PasskeyCredential, SecurityProfile
from .security import (
    limpiar_intentos_login,
    login_bloqueado,
    OTP_RESEND_DELAY,
    obtener_perfil,
    construir_enlace_recuperacion,
    emitir_codigo,
    finalizar_recuperacion,
    permitir_solicitud_recuperacion,
    registrar_login_fallido,
    resolver_usuario,
    usuario_desde_uidb64,
    validar_codigo,
)
from .tokens import token_generator

User = get_user_model()


def _enviar_codigo(user, purpose, request, enlaces=None):
    try:
        if not user.email:
            return False
        return emitir_codigo(user, purpose, request=request, enlaces=enlaces)
    except (OSError, SMTPException, BadHeaderError):
        registrar_evento('Fallo al enviar código de seguridad', request=request, user=user)
        return False


def _render_form(request, form, title, description, button_label, **extra):
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': title,
        'description': description,
        'button_label': button_label,
        **extra,
    })


@login_not_required
def login_view(request):
    if request.user.is_authenticated and request.method != 'POST':
        return redirect('perfil')

    username = request.POST.get('username', '').strip()
    password = request.POST.get('password', '')
    ip_address = request.META.get('REMOTE_ADDR')
    canonical = resolver_usuario(username)
    locked_minutes = login_bloqueado(canonical, ip_address)
    if request.method == 'POST' and locked_minutes:
        messages.warning(request, f'Acceso temporalmente bloqueado. Intenta nuevamente en {locked_minutes} minutos.')
        registrar_evento('Login bloqueado por intentos', request=request, actor_name=username or 'no identificado')
        return render(request, 'loginApp/login.html', {'form': AuthenticationForm(request)})

    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.get_user()
        profile = obtener_perfil(user)
        if not profile.correo_verificado:
            request.session['pending_email'] = user.email
            if _enviar_codigo(user, SecurityProfile.PURPOSE_VERIFY, request):
                messages.warning(request, 'Verifica tu correo antes de ingresar. Te enviamos un nuevo código.')
            else:
                messages.error(request, 'No fue posible enviar el código. Revisa la configuración del correo o intenta más tarde.')
            return redirect('verificar_correo')

        next_url = request.POST.get('next') or request.GET.get('next')
        if next_url and not url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            next_url = ''

        if profile.two_factor_enabled:
            request.session['2fa_user_id'] = user.pk
            request.session['2fa_desde'] = timezone.now().timestamp()
            request.session['2fa_next'] = next_url or ''
            request.session['2fa_intentos'] = 0
            if not profile.totp_confirmado_en:
                if _enviar_codigo(user, SecurityProfile.PURPOSE_LOGIN, request):
                    messages.info(request, 'Enviamos un código a tu correo para completar el ingreso.')
                else:
                    messages.error(request, 'No se pudo enviar el código de ingreso. Usa "Reenviar código".')
            else:
                messages.info(request, 'Ingresa el código de tu aplicación autenticadora o pide uno por correo.')
            return redirect('2fa_verificar')

        auth_login(request, user)
        request.session['session_token'] = secrets.token_urlsafe(32)
        limpiar_intentos_login(canonical, ip_address)
        if profile.recuperacion_en_curso:
            profile.recuperacion_en_curso = False
            profile.save(update_fields=['recuperacion_en_curso'])
        messages.success(request, 'Inicio de sesión exitoso.')
        if profile.debe_cambiar_contrasena:
            if _enviar_codigo(user, SecurityProfile.PURPOSE_CHANGE, request):
                request.session['cambio_obligatorio_codigo_enviado'] = True
                messages.warning(request, 'Por seguridad, define una nueva contraseña. Enviamos un código a tu correo.')
            else:
                messages.warning(request, 'Por seguridad, define una nueva contraseña. Usa "Reenviar código" si no lo recibiste.')
            return redirect('cambio_obligatorio')
        if not user.is_superuser and not UserRole.objects.filter(user=user, rol__estado=True).exists():
            messages.info(request, 'Tu cuenta requiere que administración asigne un rol antes de acceder a los módulos.')
            return redirect('perfil')
        if next_url:
            return redirect(next_url)
        return redirect('perfil')

    if request.method == 'POST':
        pending_user = User.objects.filter(username__iexact=canonical).first()
        if pending_user and password and pending_user.check_password(password):
            profile = obtener_perfil(pending_user)
            if not profile.correo_verificado:
                if not pending_user.email:
                    messages.error(request, 'Tu cuenta no tiene correo registrado para verificar. Contacta a la administración.')
                    return render(request, 'loginApp/login.html', {'form': form})
                request.session['pending_email'] = pending_user.email
                if _enviar_codigo(pending_user, SecurityProfile.PURPOSE_VERIFY, request):
                    messages.warning(request, 'Verifica tu correo antes de ingresar. Te enviamos un código.')
                else:
                    messages.error(request, 'No fue posible enviar el código. Intenta más tarde.')
                return redirect('verificar_correo')

        remaining = registrar_login_fallido(canonical, ip_address)
        if remaining:
            messages.warning(request, f'Usuario o contraseña incorrectos. Te quedan {remaining} intentos.')
        else:
            messages.error(request, 'Se alcanzó el máximo de intentos. El acceso se bloqueó por 15 minutos.')

    return render(request, 'loginApp/login.html', {'form': form})


@role_permission_required('usuarios.create')
def registro_view(request):
    form = RegistrationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        profile = obtener_perfil(user)
        profile.activar_al_verificar = True
        profile.save(update_fields=['activar_al_verificar'])
        request.session['pending_email'] = user.email
        registrar_evento('Cuenta creada', request=request, user=user)
        if _enviar_codigo(user, SecurityProfile.PURPOSE_VERIFY, request):
            messages.success(request, 'Cuenta creada. Ingresa el código enviado a tu correo para activarla.')
        else:
            messages.error(request, 'La cuenta quedó pendiente de verificación, pero no se pudo enviar el correo. Usa Reenviar código cuando SMTP esté disponible.')
        return redirect('verificar_correo')
    return _render_form(
        request, form, 'Crear cuenta',
        'Solo la administración puede crear cuentas. Registra el usuario y verifica el correo para activarla.',
        'Crear cuenta', secondary_url='perfil', secondary_label='Volver al perfil',
    )


@login_not_required
def verificar_correo(request):
    email = request.session.get('pending_email')
    if not email:
        messages.info(request, 'Solicita nuevamente la verificación desde el inicio de sesión.')
        return redirect('login')

    resend_seconds = 0
    pending_user = User.objects.filter(email__iexact=email).first()
    if pending_user:
        pending_profile = obtener_perfil(pending_user)
        if pending_profile.ultimo_envio_codigo:
            remaining = (pending_profile.ultimo_envio_codigo + OTP_RESEND_DELAY - timezone.now()).total_seconds()
            resend_seconds = max(0, math.ceil(remaining))

    form = OTPForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = User.objects.filter(email__iexact=email).first()
        if user:
            profile = obtener_perfil(user)
            result, remaining = validar_codigo(
                profile, form.cleaned_data['code'], SecurityProfile.PURPOSE_VERIFY, request=request,
            )
            if result == 'valid':
                profile.correo_verificado = True
                activate = profile.activar_al_verificar
                profile.activar_al_verificar = False
                profile.save(update_fields=['correo_verificado', 'activar_al_verificar'])
                if activate and not user.is_active:
                    user.is_active = True
                    user.save(update_fields=['is_active'])
                registrar_evento('Correo verificado', request=request, user=user)
                request.session.pop('pending_email', None)
                messages.success(request, 'Correo verificado correctamente.')
                return redirect('login')
            if result == 'blocked':
                messages.warning(request, f'Verificación bloqueada temporalmente. Intenta en {remaining} minutos.')
            elif result == 'invalid':
                messages.warning(request, f'Código inválido. Te quedan {remaining} intentos.')
            else:
                messages.error(request, 'Código inválido o vencido. Solicita uno nuevo.')
        else:
            messages.error(request, 'Código inválido o vencido. Solicita uno nuevo.')

    return _render_form(
        request, form, 'Verificar correo',
        f'Ingresa el código de seis dígitos enviado a {email}. Tiene una vigencia de 15 minutos.',
        'Verificar correo', secondary_url='reenviar_verificacion',
        secondary_label='Reenviar código', secondary_is_post=True,
        resend_seconds=resend_seconds,
    )


@login_not_required
@require_POST
def reenviar_verificacion(request):
    email = request.session.get('pending_email')
    user = User.objects.filter(email__iexact=email).first() if email else None
    sent = bool(user and _enviar_codigo(user, SecurityProfile.PURPOSE_VERIFY, request))
    if sent:
        messages.success(request, 'Enviamos un nuevo código de verificación.')
    elif user:
        messages.warning(request, 'Espera un minuto antes de solicitar otro código o revisa la configuración SMTP.')
    else:
        messages.info(request, 'Si la cuenta está pendiente, enviaremos un código al correo registrado.')
    return redirect('verificar_correo')


@login_not_required
def solicitar_recuperacion(request):
    form = EmailForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email'].strip().lower()
        permitido = permitir_solicitud_recuperacion(request)
        user = User.objects.filter(email__iexact=email).first()
        if user and permitido:
            profile = obtener_perfil(user)
            if profile.correo_verificado:
                if user.is_active:
                    user.is_active = False
                    user.save(update_fields=['is_active'])
                    registrar_evento('Cuenta desactivada para recuperación', request=request, user=user)
                if not profile.recuperacion_en_curso:
                    profile.recuperacion_en_curso = True
                    profile.save(update_fields=['recuperacion_en_curso'])
                _enviar_codigo(
                    user, SecurityProfile.PURPOSE_RESET, request,
                    enlaces={'web': construir_enlace_recuperacion(user, request=request)},
                )
        if not permitido:
            registrar_evento('Recuperación limitada por IP', request=request)
        registrar_evento('Solicitud recuperación contraseña', request=request)
        request.session['recovery_email'] = email
        messages.success(
            request,
            'Si existe una cuenta verificada para ese correo, recibirás un código de seguridad. '
            'La cuenta quedará inactiva hasta que definas una nueva contraseña.',
        )
        return redirect('verificar_codigo_recuperacion')
    return _render_form(
        request, form, 'Recuperar contraseña',
        'Ingresa el correo asociado a tu cuenta. Si está registrado, recibirás un código de seis '
        'dígitos. Por seguridad, la cuenta quedará inactiva hasta que crees una nueva contraseña.',
        'Enviar código', secondary_url='login', secondary_label='Volver al inicio de sesión',
    )


@login_not_required
def verificar_codigo_recuperacion(request):
    email = request.session.get('recovery_email')
    if not email:
        messages.info(request, 'Solicita nuevamente la recuperación de contraseña.')
        return redirect('solicitar_recuperacion')

    user = User.objects.filter(email__iexact=email).first()
    resend_seconds = 0
    if user:
        profile = obtener_perfil(user)
        if profile.ultimo_envio_codigo:
            remaining = (profile.ultimo_envio_codigo + OTP_RESEND_DELAY - timezone.now()).total_seconds()
            resend_seconds = max(0, math.ceil(remaining))

    form = OTPForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if user:
            profile = obtener_perfil(user)
            result, remaining = validar_codigo(
                profile, form.cleaned_data['code'], SecurityProfile.PURPOSE_RESET, request=request,
            )
            if result == 'valid':
                request.session.pop('recovery_email', None)
                messages.success(request, 'Código verificado. Define tu nueva contraseña.')
                return redirect(construir_enlace_recuperacion(user))
            if result == 'blocked':
                messages.warning(request, f'Verificación bloqueada temporalmente. Intenta en {remaining} minutos.')
            elif result == 'invalid':
                messages.warning(request, f'Código inválido. Te quedan {remaining} intentos.')
            else:
                messages.error(request, 'Código inválido o vencido. Solicita uno nuevo.')
        else:
            messages.error(request, 'Código inválido o vencido. Solicita uno nuevo.')

    return _render_form(
        request, form, 'Verificar código',
        f'Ingresa el código de seis dígitos enviado a {email}. Tiene una vigencia de 15 minutos.',
        'Verificar código', secondary_url='reenviar_codigo_recuperacion',
        secondary_label='Reenviar código', secondary_is_post=True,
        resend_seconds=resend_seconds,
    )


@login_not_required
@require_POST
def reenviar_codigo_recuperacion(request):
    email = request.session.get('recovery_email')
    user = User.objects.filter(email__iexact=email).first() if email else None
    sent = bool(
        user
        and _enviar_codigo(
            user, SecurityProfile.PURPOSE_RESET, request,
            enlaces={'web': construir_enlace_recuperacion(user, request=request)},
        )
    )
    if sent:
        messages.success(request, 'Enviamos un nuevo código de seguridad.')
    elif user:
        messages.warning(request, 'Espera un minuto antes de solicitar otro código o revisa la configuración SMTP.')
    else:
        messages.info(request, 'Si la cuenta está registrada, enviaremos un código al correo.')
    return redirect('verificar_codigo_recuperacion')


@login_required
def mantener_sesion(request):
    """Devuelve la vigencia confirmada por el servidor para la página abierta."""
    limite = settings.SESSION_IDLE_TIMEOUT
    restante = max(0, float(request.session['last_activity']) + limite - time.time())
    response = JsonResponse({'ok': True, 'restante_ms': int(restante * 1000)})
    response['Cache-Control'] = 'no-store'
    return response


@login_required
@require_POST
def completar_tour(request):
    """Marca el tour de bienvenida como completado (se muestra solo una vez)."""
    perfil = obtener_perfil(request.user)
    if not perfil.tour_completado:
        perfil.tour_completado = True
        perfil.save(update_fields=['tour_completado'])
    return JsonResponse({'ok': True})


@login_required
@require_POST
def reiniciar_tour(request):
    """Permite repetir el tour de inicio desde el perfil o la barra lateral."""
    perfil = obtener_perfil(request.user)
    if perfil.tour_completado:
        perfil.tour_completado = False
        perfil.save(update_fields=['tour_completado'])
    messages.info(request, 'El tour de inicio se repetirá ahora.')
    return redirect('inicio')


def _limpiar_pendiente_2fa(request):
    for clave in ('2fa_user_id', '2fa_desde', '2fa_next', '2fa_intentos', '2fa_setup_secret'):
        request.session.pop(clave, None)


def _usuario_2fa_pendiente(request):
    user_id = request.session.get('2fa_user_id')
    try:
        desde = float(request.session.get('2fa_desde') or 0)
    except (TypeError, ValueError):
        desde = 0
    if not user_id or not desde or time.time() - desde > 600:
        return None
    return User.objects.filter(pk=user_id, is_active=True).first()


def _totp_valido(profile, codigo):
    if not profile.totp_secret or not codigo:
        return False
    if not pyotp.TOTP(profile.totp_secret).verify(codigo, valid_window=1):
        return False
    paso = int(time.time()) // 30
    if profile.totp_ultimo_paso and paso <= profile.totp_ultimo_paso:
        return False
    profile.totp_ultimo_paso = paso
    profile.save(update_fields=['totp_ultimo_paso'])
    return True


def _qr_data_uri(uri):
    imagen = qrcode.make(uri)
    buffer = io.BytesIO()
    imagen.save(buffer, format='PNG')
    return base64.b64encode(buffer.getvalue()).decode('ascii')


def _contexto_confirmacion_2fa(profile, secreto):
    uri = pyotp.TOTP(secreto).provisioning_uri(
        name=profile.user.email or profile.user.get_username(),
        issuer_name='SGR La Serena',
    )
    return {
        'paso': 'confirmar',
        'secreto': secreto,
        'qr': _qr_data_uri(uri),
    }


@login_required
def two_factor_configurar(request):
    perfil = obtener_perfil(request.user)
    if perfil.two_factor_enabled:
        messages.info(request, 'La autenticación en dos pasos ya está activa.')
        return redirect('perfil')

    contexto = {'paso': 'password'}
    if request.method == 'POST':
        accion = (request.POST.get('accion') or '').strip()
        if accion == 'generar':
            if not request.user.check_password(request.POST.get('password') or ''):
                messages.error(request, 'La contraseña actual no es correcta.')
            else:
                secreto = pyotp.random_base32()
                request.session['2fa_setup_secret'] = secreto
                contexto = _contexto_confirmacion_2fa(perfil, secreto)
        elif accion == 'confirmar':
            secreto = request.session.get('2fa_setup_secret')
            codigo = (request.POST.get('codigo') or '').strip()
            if not secreto:
                messages.error(request, 'La configuración expiró. Vuelve a comenzar.')
            elif not pyotp.TOTP(secreto).verify(codigo, valid_window=1):
                messages.error(request, 'El código no es válido. Revisa la hora de tu teléfono e intenta otra vez.')
                contexto = _contexto_confirmacion_2fa(perfil, secreto)
            else:
                perfil.totp_secret = secreto
                perfil.totp_confirmado_en = timezone.now()
                perfil.two_factor_enabled = True
                perfil.totp_ultimo_paso = None
                perfil.save(update_fields=[
                    'totp_secret', 'totp_confirmado_en', 'two_factor_enabled',
                    'totp_ultimo_paso',
                ])
                request.session.pop('2fa_setup_secret', None)
                registrar_evento('2FA activado', request=request, user=request.user)
                messages.success(
                    request,
                    'Autenticación en dos pasos activada. Si pierdes el teléfono, '
                    'podrás pedir un código a tu correo desde la pantalla de ingreso.',
                )
                return redirect('perfil')
    return render(request, 'loginApp/2fa_configurar.html', contexto)


@login_required
@require_POST
def two_factor_desactivar(request):
    perfil = obtener_perfil(request.user)
    if not request.user.check_password(request.POST.get('password') or ''):
        messages.error(request, 'La contraseña actual no es correcta.')
        return redirect('perfil')
    perfil.two_factor_enabled = False
    # El valor vacío elimina la semilla anterior al desactivar el segundo factor.
    perfil.totp_secret = ''  # nosec B105
    perfil.totp_confirmado_en = None
    perfil.totp_ultimo_paso = None
    perfil.save(update_fields=[
        'two_factor_enabled', 'totp_secret', 'totp_confirmado_en', 'totp_ultimo_paso',
    ])
    registrar_evento('2FA desactivado', request=request, user=request.user)
    messages.success(request, 'Autenticación en dos pasos desactivada.')
    return redirect('perfil')


@login_not_required
def two_factor_verificar(request):
    user = _usuario_2fa_pendiente(request)
    if user is None:
        _limpiar_pendiente_2fa(request)
        messages.warning(request, 'La verificación expiró. Inicia sesión nuevamente.')
        return redirect('login')

    perfil = obtener_perfil(user)
    if request.method == 'POST':
        codigo = (request.POST.get('codigo') or '').strip()
        valido = _totp_valido(perfil, codigo)
        if not valido:
            resultado, _restantes = validar_codigo(
                perfil, codigo, SecurityProfile.PURPOSE_LOGIN, request=request,
            )
            valido = resultado == 'valid'

        if valido:
            auth_login(request, user)
            request.session['session_token'] = secrets.token_urlsafe(32)
            limpiar_intentos_login(
                resolver_usuario(user.username), request.META.get('REMOTE_ADDR'),
            )
            if perfil.recuperacion_en_curso:
                perfil.recuperacion_en_curso = False
                perfil.save(update_fields=['recuperacion_en_curso'])
            next_url = request.session.get('2fa_next') or ''
            _limpiar_pendiente_2fa(request)
            messages.success(request, 'Inicio de sesión verificado con 2FA.')
            registrar_evento('Login 2FA completado', request=request, user=user)
            if perfil.debe_cambiar_contrasena:
                if _enviar_codigo(user, SecurityProfile.PURPOSE_CHANGE, request):
                    request.session['cambio_obligatorio_codigo_enviado'] = True
                return redirect('cambio_obligatorio')
            if not user.is_superuser and not UserRole.objects.filter(
                user=user, rol__estado=True,
            ).exists():
                messages.info(request, 'Tu cuenta requiere que administración asigne un rol.')
                return redirect('perfil')
            return redirect(next_url or 'perfil')

        intentos = int(request.session.get('2fa_intentos', 0)) + 1
        request.session['2fa_intentos'] = intentos
        registrar_evento('Login 2FA fallido', request=request, user=user)
        if intentos >= 5:
            _limpiar_pendiente_2fa(request)
            messages.error(request, 'Demasiados intentos. Inicia sesión nuevamente.')
            return redirect('login')
        messages.error(request, f'Código incorrecto. Intentos restantes: {5 - intentos}.')

    return render(request, 'loginApp/2fa_verificar.html', {
        'tiene_totp': bool(perfil.totp_confirmado_en),
        'correo': user.email,
    })


@login_not_required
@require_POST
def two_factor_reenviar(request):
    user = _usuario_2fa_pendiente(request)
    if user is None:
        _limpiar_pendiente_2fa(request)
        messages.warning(request, 'La verificación expiró. Inicia sesión nuevamente.')
        return redirect('login')
    if _enviar_codigo(user, SecurityProfile.PURPOSE_LOGIN, request):
        messages.success(request, 'Enviamos un nuevo código a tu correo.')
    else:
        messages.error(request, 'Espera un momento antes de pedir otro código.')
    return redirect('2fa_verificar')


def _passkey_entorno(request):
    """RP ID y origen válidos para WebAuthn (siempre sobre HTTPS)."""
    if not request.is_secure():
        return None, None, JsonResponse(
            {'ok': False, 'error': 'https_required'},
            status=400,
        )
    rp_id = settings.PASSKEY_RP_ID or request.get_host().split(':')[0]
    origin = settings.PASSKEY_ORIGIN or f'{request.scheme}://{request.get_host()}'
    return rp_id, origin, None


@login_required
@require_POST
def passkey_registrar_opciones(request):
    rp_id, origin, error = _passkey_entorno(request)
    if error is not None:
        return error
    existentes = list(PasskeyCredential.objects.filter(user=request.user))
    opciones = generate_registration_options(
        rp_id=rp_id,
        rp_name=settings.PASSKEY_RP_NAME,
        user_id=str(request.user.pk).encode(),
        user_name=request.user.get_username(),
        user_display_name=request.user.get_full_name() or request.user.get_username(),
        exclude_credentials=[
            PublicKeyCredentialDescriptor(id=base64url_to_bytes(credential.credential_id))
            for credential in existentes
        ],
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
    )
    request.session['passkey_challenge'] = bytes_to_base64url(opciones.challenge)
    return JsonResponse(json.loads(options_to_json(opciones)))


@login_required
@require_POST
def passkey_registrar(request):
    rp_id, origin, error = _passkey_entorno(request)
    if error is not None:
        return error
    challenge = request.session.pop('passkey_challenge', None)
    if not challenge:
        return JsonResponse({'ok': False, 'error': 'challenge_missing'}, status=400)
    try:
        payload = json.loads(request.body or '{}')
        credential = payload.get('credential') or payload
        verified = verify_registration_response(
            credential=credential,
            expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=rp_id,
            expected_origin=origin,
            require_user_verification=True,
        )
    except Exception as exc:
        return JsonResponse(
            {'ok': False, 'error': 'verification_failed', 'detail': str(exc)},
            status=400,
        )

    credential_id = bytes_to_base64url(verified.credential_id)
    PasskeyCredential.objects.update_or_create(
        credential_id=credential_id,
        defaults={
            'user': request.user,
            'public_key': bytes_to_base64url(verified.credential_public_key),
            'sign_count': verified.sign_count,
            'device_type': str(verified.credential_device_type),
            'backed_up': verified.credential_backed_up,
            'nombre': str(payload.get('nombre') or '')[:80],
        },
    )
    registrar_evento('Passkey registrada', request=request, user=request.user)
    return JsonResponse({'ok': True})


@login_not_required
@require_POST
def passkey_login_opciones(request):
    rp_id, origin, error = _passkey_entorno(request)
    if error is not None:
        return error
    opciones = generate_authentication_options(
        rp_id=rp_id,
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    request.session['passkey_challenge'] = bytes_to_base64url(opciones.challenge)
    return JsonResponse(json.loads(options_to_json(opciones)))


@login_not_required
@require_POST
def passkey_login(request):
    rp_id, origin, error = _passkey_entorno(request)
    if error is not None:
        return error
    challenge = request.session.pop('passkey_challenge', None)
    if not challenge:
        return JsonResponse({'ok': False, 'error': 'challenge_missing'}, status=400)
    try:
        payload = json.loads(request.body or '{}')
        credential = payload.get('credential') or payload
        credential_id = str(credential.get('id') or credential.get('rawId') or '').rstrip('=')
        passkey = PasskeyCredential.objects.select_related('user').filter(
            credential_id=credential_id,
        ).first()
        if passkey is None:
            return JsonResponse({'ok': False, 'error': 'unknown_credential'}, status=400)
        verified = verify_authentication_response(
            credential=credential,
            expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=rp_id,
            expected_origin=origin,
            credential_public_key=base64url_to_bytes(passkey.public_key),
            credential_current_sign_count=passkey.sign_count,
            require_user_verification=True,
        )
    except Exception as exc:
        return JsonResponse(
            {'ok': False, 'error': 'verification_failed', 'detail': str(exc)},
            status=400,
        )

    user = passkey.user
    perfil = obtener_perfil(user)
    if not user.is_active or not perfil.correo_verificado:
        return JsonResponse({'ok': False, 'error': 'account_unavailable'}, status=403)

    passkey.sign_count = verified.new_sign_count
    passkey.ultimo_uso = timezone.now()
    passkey.save(update_fields=['sign_count', 'ultimo_uso'])

    auth_login(request, user, backend=settings.AUTHENTICATION_BACKENDS[0])
    request.session['session_token'] = secrets.token_urlsafe(32)
    registrar_evento('Login con passkey', request=request, user=user)
    destino = 'cambio_obligatorio' if perfil.debe_cambiar_contrasena else 'perfil'
    return JsonResponse({'ok': True, 'redirect': reverse(destino)})


@login_required
@require_POST
def passkey_eliminar(request, passkey_id):
    PasskeyCredential.objects.filter(pk=passkey_id, user=request.user).delete()
    messages.success(request, 'Passkey eliminada.')
    registrar_evento('Passkey eliminada', request=request, user=request.user)
    return redirect('perfil')


@login_not_required
def restablecer_contrasena(request, uidb64, token):
    user = usuario_desde_uidb64(uidb64)
    if user is None or not token_generator.check_token(user, token):
        messages.error(request, 'El enlace de recuperación no es válido o ya venció. Solicita uno nuevo.')
        return redirect('solicitar_recuperacion')

    form = SecureSetPasswordForm(user, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        finalizar_recuperacion(user, form, request=request)
        messages.success(request, 'La contraseña se actualizó correctamente. Ya puedes iniciar sesión.')
        return redirect('login')
    return _render_form(
        request, form, 'Crear nueva contraseña',
        'Define una contraseña nueva que cumpla la política de seguridad.',
        'Guardar contraseña',
    )


@login_required
def cambio_obligatorio(request):
    """Cambio de contraseña temporal en dos pasos, sin pedir la clave actual.

    Paso 1: código de 6 dígitos enviado al correo. Si se verifica (HTTP 200),
    se habilita el paso 2 en la misma sesión y sin cerrar sesión.
    """
    profile = obtener_perfil(request.user)
    if not profile.debe_cambiar_contrasena:
        return redirect('perfil')

    verificado = bool(request.session.get('cambio_obligatorio_verificado'))
    codigo_enviado = bool(request.session.get('cambio_obligatorio_codigo_enviado'))
    codigo_form = OTPForm()
    clave_form = SecureSetPasswordForm(request.user)

    if request.method == 'POST':
        accion = request.POST.get('accion')

        if accion == 'verificar':
            codigo_form = OTPForm(request.POST)
            if codigo_form.is_valid():
                result, remaining = validar_codigo(
                    profile, codigo_form.cleaned_data['code'],
                    SecurityProfile.PURPOSE_CHANGE, request=request,
                )
                if result == 'valid':
                    request.session['cambio_obligatorio_verificado'] = True
                    request.session['password_change_started'] = timezone.now().isoformat()
                    request.session['cambio_obligatorio_codigo_enviado'] = False
                    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                        return JsonResponse({'ok': True, 'next': reverse('cambio_obligatorio')})
                    messages.success(request, 'Código verificado. Ahora define tu nueva contraseña.')
                    return redirect('cambio_obligatorio')
                if result == 'blocked':
                    messages.warning(request, f'Verificación bloqueada temporalmente. Intenta en {remaining} minutos.')
                elif result == 'invalid':
                    messages.warning(request, f'Código inválido. Te quedan {remaining} intentos.')
                else:
                    messages.error(request, 'Código inválido o vencido. Solicita uno nuevo.')
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    'ok': False,
                    'errors': codigo_form.errors.get_json_data(),
                }, status=400)

        elif accion == 'guardar':
            if not verificado:
                messages.error(request, 'Primero verifica el código enviado a tu correo.')
                return redirect('cambio_obligatorio')
            clave_form = SecureSetPasswordForm(request.user, request.POST)
            if clave_form.is_valid():
                clave_form.save()
                update_session_auth_hash(request, request.user)
                profile.debe_cambiar_contrasena = False
                profile.recuperacion_en_curso = False
                profile.save(update_fields=['debe_cambiar_contrasena', 'recuperacion_en_curso'])
                request.session.pop('cambio_obligatorio_verificado', None)
                request.session.pop('cambio_obligatorio_codigo_enviado', None)
                request.session.pop('password_change_started', None)
                registrar_evento('Contraseña temporal cambiada', request=request, user=request.user)
                messages.success(request, 'Contraseña actualizada. Ya puedes usar el sistema normalmente.')
                return redirect('perfil')

        elif accion == 'reenviar':
            if _enviar_codigo(request.user, SecurityProfile.PURPOSE_CHANGE, request):
                request.session['cambio_obligatorio_codigo_enviado'] = True
                messages.success(request, 'Enviamos un nuevo código a tu correo.')
            else:
                messages.warning(request, 'Espera un minuto antes de solicitar otro código.')
            return redirect('cambio_obligatorio')

    # Si se llegó por force_login o se perdió el código, emitir uno vigente.
    if not verificado and not codigo_enviado:
        code_is_current = (
            profile.tipo_codigo == SecurityProfile.PURPOSE_CHANGE
            and profile.fecha_codigo is not None
            and timezone.now() - profile.fecha_codigo < timedelta(minutes=15)
        )
        if not code_is_current and _enviar_codigo(request.user, SecurityProfile.PURPOSE_CHANGE, request):
            request.session['cambio_obligatorio_codigo_enviado'] = True

    return render(request, 'loginApp/cambio_obligatorio.html', {
        'codigo_form': codigo_form,
        'clave_form': clave_form,
        'verificado': verificado,
    })


@login_required
def perfil(request):
    roles = UserRole.objects.filter(user=request.user, rol__estado=True).select_related('rol')
    return render(request, 'loginApp/perfil.html', {
        'roles': roles,
        'passkeys': request.user.passkeys.all(),
        'perfil_seguridad': obtener_perfil(request.user),
    })


@login_required
def iniciar_cambio_contrasena(request):
    form = ChangePasswordStartForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if not request.user.check_password(form.cleaned_data['current_password']):
            messages.error(request, 'La contraseña actual no es correcta.')
        elif not obtener_perfil(request.user).correo_verificado or not request.user.email:
            messages.error(request, 'Debes tener un correo verificado para cambiar la contraseña.')
        elif _enviar_codigo(request.user, SecurityProfile.PURPOSE_CHANGE, request):
            request.session['password_change_started'] = timezone.now().isoformat()
            messages.success(request, 'Enviamos un código de confirmación a tu correo.')
            return redirect('confirmar_cambio_contrasena')
        else:
            messages.error(request, 'No fue posible enviar el código. Intenta más tarde.')
    return _render_form(
        request, form, 'Cambiar contraseña',
        'Confirma tu contraseña actual. Enviaremos un código al correo verificado de tu cuenta.',
        'Enviar código', secondary_url='perfil', secondary_label='Volver al perfil',
    )


@login_required
def confirmar_cambio_contrasena(request):
    started = request.session.get('password_change_started')
    try:
        started_at = datetime.fromisoformat(started) if started else None
    except ValueError:
        started_at = None
    if not started_at or timezone.now() - started_at > timedelta(minutes=15):
        request.session.pop('password_change_started', None)
        messages.error(request, 'La solicitud venció. Inicia nuevamente el cambio de contraseña.')
        return redirect('iniciar_cambio_contrasena')

    form = ChangePasswordFinishForm(request.user, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        profile = obtener_perfil(request.user)
        result, remaining = validar_codigo(
            profile, form.cleaned_data['code'], SecurityProfile.PURPOSE_CHANGE, request=request,
        )
        if result == 'valid':
            form.save()
            update_session_auth_hash(request, request.user)
            request.session.pop('password_change_started', None)
            if profile.debe_cambiar_contrasena:
                profile.debe_cambiar_contrasena = False
                profile.save(update_fields=['debe_cambiar_contrasena'])
            registrar_evento('Contraseña cambiada', request=request, user=request.user)
            messages.success(request, 'La contraseña se cambió correctamente.')
            return redirect('perfil')
        if result == 'invalid':
            messages.warning(request, f'Código inválido. Te quedan {remaining} intentos.')
        elif result == 'blocked':
            messages.warning(request, f'Validación bloqueada temporalmente. Intenta en {remaining} minutos.')
        else:
            messages.error(request, 'Código inválido o vencido. Inicia nuevamente el cambio.')
    return _render_form(
        request, form, 'Confirmar cambio de contraseña',
        'Ingresa el código recibido y define tu nueva contraseña.',
        'Cambiar contraseña',
    )


@login_not_required
@require_POST
def logout_view(request):
    if request.user.is_authenticated:
        perfil = obtener_perfil(request.user)
        if perfil.debe_cambiar_contrasena:
            messages.warning(request, 'Debes cambiar la contraseña temporal antes de cerrar la sesión.')
            return redirect('cambio_obligatorio')
    logout(request)
    messages.info(request, 'La sesión se cerró correctamente.')
    return redirect('login')


@login_required
@require_POST
def cambiar_delegacion(request):
    from .security import delegaciones_para_sesion

    try:
        delegacion_id = int(request.POST.get('delegacion_id') or 0)
    except (TypeError, ValueError):
        delegacion_id = 0

    autorizadas = delegaciones_para_sesion(request.user)

    if delegacion_id and autorizadas.filter(pk=delegacion_id).exists():
        request.session['delegacion_activa_id'] = delegacion_id
    else:
        request.session.pop('delegacion_activa_id', None)

    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER')
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect('perfil')
@login_required
@require_POST
def cambiar_alcance_listados(request):
    from django.urls import Resolver404, resolve
    from urllib.parse import urlsplit
    from .security import MODULOS_CON_ALCANCE, puede_elegir_alcance

    destino = request.POST.get('next', '')
    if not url_has_allowed_host_and_scheme(destino, {request.get_host()}, require_https=request.is_secure()):
        return redirect('perfil')
    try:
        modulo = resolve(urlsplit(destino).path).url_name
    except Resolver404:
        return redirect('perfil')
    if modulo in MODULOS_CON_ALCANCE and puede_elegir_alcance(request.user, modulo):
        request.session['alcance_listados'] = 'delegacion' if request.POST.get('local') else 'total'
    return redirect(destino)
