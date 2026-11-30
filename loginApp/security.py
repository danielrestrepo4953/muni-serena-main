import hashlib
import hmac
from html import escape
import secrets
from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.core.cache import cache
from django.core.mail import EmailMultiAlternatives
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from auditoriaApp.services import registrar_evento
from sgr_project.crypto import huella_rut
from .models import LoginAttempt, SecurityProfile
from .tokens import token_generator

OTP_TTL = timedelta(minutes=15)
LOCK_DURATION = timedelta(minutes=15)
OTP_MAX_ATTEMPTS = 5
LOGIN_MAX_ATTEMPTS = 5
OTP_RESEND_DELAY = timedelta(seconds=60)
RECOVERY_MAX_PER_HOUR = 3
RECOVERY_WINDOW = timedelta(hours=1)

_MAYUSCULAS = 'ABCDEFGHJKLMNPQRSTUVWXYZ'
_MINUSCULAS = 'abcdefghijkmnpqrstuvwxyz'
_DIGITOS = '23456789'
_ESPECIALES = '!@#$%&*?'


def generar_password_temporal(largo=14):
    """Contraseña aleatoria que cumple la política (mayúscula, minúscula, dígito y especial)."""
    caracteres = [
        secrets.choice(_MAYUSCULAS),
        secrets.choice(_MINUSCULAS),
        secrets.choice(_DIGITOS),
        secrets.choice(_ESPECIALES),
    ]
    alfabeto = _MAYUSCULAS + _MINUSCULAS + _DIGITOS + _ESPECIALES
    caracteres += [secrets.choice(alfabeto) for _ in range(max(0, largo - len(caracteres)))]
    secrets.SystemRandom().shuffle(caracteres)
    return ''.join(caracteres)


def obtener_perfil(user):
    profile, _ = SecurityProfile.objects.get_or_create(user=user)
    return profile


def resolver_usuario(identifier):
    """Devuelve el username canónico a partir de username, correo o RUT."""
    User = get_user_model()
    user = User.objects.filter(username__iexact=identifier).first()
    if user is None:
        user = User.objects.filter(email__iexact=identifier).first()
    if user is None:
        perfil = SecurityProfile.objects.filter(
            rut_hash=huella_rut(identifier),
        ).select_related('user').first()
        if perfil is not None:
            user = perfil.user
    return user.get_username() if user else identifier


def delegacion_de(user):
    """Delegación (municipio) asignada a la cuenta, o None si es una cuenta global."""
    perfil = getattr(user, 'security_profile', None)
    return perfil.delegacion if perfil else None


def es_vision_global(user):
    """True si la cuenta tiene visión de TODAS las delegaciones (Alcalde/Administrador).

    Es una capacidad de **supervisión** (ver todos los tableros y delegaciones),
    no un acceso a datos sensibles: los permisos por módulo se siguen validando
    aparte con `role_permission_required` / `capability_required`, y el login
    mantiene su control (correo verificado, OTP, bloqueos).
    """
    if not getattr(user, 'is_authenticated', False):
        return False
    if user.is_superuser:
        return True
    from rolCRUDApp.models import UserRole

    return UserRole.objects.filter(user=user, rol__estado=True, rol__tipo_rol='admin').exists()


def delegaciones_para_sesion(user):
    from gestion_institucional.models import Delegacion

    if es_vision_global(user):
        return Delegacion.objects.filter(activo=True)
    perfil = getattr(user, 'security_profile', None)
    if perfil is None:
        return Delegacion.objects.none()
    autorizadas = perfil.delegaciones_autorizadas.filter(activo=True)
    if not autorizadas.exists() and perfil.delegacion_id:
        return Delegacion.objects.filter(pk=perfil.delegacion_id)
    return autorizadas


def delegacion_activa_de(request):
    """Delegación activa de la sesión (la que el usuario eligió en la cabecera)."""
    user = request.user
    perfil = getattr(user, 'security_profile', None)
    if perfil is None:
        return None
    autorizadas = list(delegaciones_para_sesion(user))

    activa_id = request.session.get('delegacion_activa_id')
    if activa_id:
        activa = next((d for d in autorizadas if d.pk == activa_id), None)
        if activa is not None:
            return activa
    principal = next((d for d in autorizadas if d.pk == perfil.delegacion_id), None)
    if autorizadas:
        return principal or autorizadas[0]
    return perfil.delegacion


def periodo_medicion_activo(delegacion):
    """Período de medición vigente para la delegación seleccionada."""
    from configurarMetasApp.models import periodo_vigente

    periodo = periodo_vigente(delegacion=delegacion) if delegacion else None
    return periodo if periodo is not None and periodo.esta_vigente else None


def delegacion_filtro(request):
    """Delegación por la que corresponde filtrar, o None si la cuenta tiene visión global."""
    if es_vision_global(request.user):
        return None
    return delegacion_activa_de(request) or delegacion_de(request.user)


MODULOS_CON_ALCANCE = {
    'tubo_tablero', 'lista_casos', 'dashboard_evidencias', 'actividades_app_lista',
    'vecinos_lista', 'juntas_lista', 'ficha_personal_lista',
}


def puede_elegir_alcance(user, modulo):
    from rolCRUDApp.decorators import user_has_role_permission

    return es_vision_global(user) or (
        modulo == 'tubo_tablero' and user_has_role_permission(user, 'agenda.manage_all')
    )


def filtrar_alcance_listado(request, queryset, campo='delegacion'):
    modulo = getattr(getattr(request, 'resolver_match', None), 'url_name', None)
    if (modulo in MODULOS_CON_ALCANCE and puede_elegir_alcance(request.user, modulo)
            and request.session.get('alcance_listados') == 'delegacion'):
        delegacion = delegacion_activa_de(request)
        return queryset.filter(**{campo: delegacion}) if delegacion else queryset.none()
    return queryset


def aplicar_filtro_delegacion(request, queryset, campo='delegacion'):
    """Acota un queryset a la delegación del usuario.

    Visión global (Alcalde/Administrador/superusuario): sin filtro.
    Delegado: solo los registros de su delegación activa; si no tiene ninguna, vacío.
    """
    if es_vision_global(request.user):
        return queryset
    delegacion = delegacion_activa_de(request) or delegacion_de(request.user)
    if delegacion is None:
        return queryset.none()
    return queryset.filter(**{campo: delegacion})


def _bloque_enlaces_html(enlaces):
    if not enlaces:
        return ''
    web = enlaces.get('web')
    apertura = enlaces.get('apertura')
    android = enlaces.get('android')
    partes = []
    if apertura and android:
        partes.append(
            '<p style="color: #555555; font-size: 15px; margin: 20px 0 8px;">'
            'O abre este enlace en la aplicación Android:</p>'
            f'<p style="margin: 0 0 8px;"><a href="{escape(apertura)}" '
            'style="display: inline-block; background: #b80003; color: #ffffff; '
            'text-decoration: none; font-size: 15px; font-weight: 700; padding: 12px 22px; '
            'border-radius: 8px;">Abrir aplicación</a></p>'
            f'<p style="word-break: break-all; font-size: 12px; color: #940003; margin: 0 0 8px;">'
            f'{escape(android)}</p>'
        )
    if web:
        partes.append(
            '<p style="color: #777777; font-size: 13px; margin: 12px 0 6px;">'
            'Si prefieres el navegador, usa este enlace:</p>'
            f'<p style="word-break: break-all; font-size: 12px; color: #940003; margin: 0;">'
            f'{escape(web)}</p>'
        )
    return ''.join(partes)


def _texto_enlaces(enlaces):
    if not enlaces:
        return ''
    lineas = []
    if enlaces.get('apertura') and enlaces.get('android'):
        lineas.append(f'Abre este enlace en la aplicación Android: {enlaces["apertura"]}')
        lineas.append(f'Enlace directo Android: {enlaces["android"]}')
    if enlaces.get('web'):
        lineas.append(f'Enlace web: {enlaces["web"]}')
    return ('\n\n' + '\n'.join(lineas)) if lineas else ''


def _correo_html(purpose, code, enlaces=None):
    titulo = {
        SecurityProfile.PURPOSE_VERIFY: 'Verifica tu correo',
        SecurityProfile.PURPOSE_RESET: 'Recupera tu contraseña',
        SecurityProfile.PURPOSE_CHANGE: 'Confirma el cambio de contraseña',
        SecurityProfile.PURPOSE_LOGIN: 'Completa tu inicio de sesión',
    }[purpose]
    cuerpo = {
        SecurityProfile.PURPOSE_VERIFY: 'Hemos recibido una solicitud para verificar tu correo electrónico.',
        SecurityProfile.PURPOSE_RESET: 'Hemos recibido una solicitud para recuperar tu contraseña.',
        SecurityProfile.PURPOSE_CHANGE: 'Hemos recibido una solicitud para cambiar tu contraseña.',
        SecurityProfile.PURPOSE_LOGIN: 'Tu contraseña fue verificada. Usa este código para completar el ingreso con 2FA.',
    }[purpose]
    return f'''<div style="font-family: Arial, Helvetica, sans-serif; max-width: 520px; margin: 0 auto; border: 1px solid #e5e5e5; border-top: 6px solid #b80003; border-radius: 8px; overflow: hidden; background: #ffffff;">
    <div style="padding: 28px 32px; text-align: center;">
        <h2 style="color: #b80003; margin: 0 0 12px; font-size: 20px;">{titulo}</h2>
        <p style="color: #555555; font-size: 16px; margin: 0 0 8px;">{cuerpo}</p>
        <p style="color: #555555; font-size: 16px; margin: 0 0 20px;">Tu código de seguridad es:</p>
        <div style="font-family: 'Courier New', monospace; letter-spacing: 10px; font-size: 38px; font-weight: 700; color: #940003; background: #f6dddd; border: 1px solid #b80003; border-radius: 8px; padding: 18px 12px;">{code}</div>
        <p style="color: #777777; font-size: 14px; margin: 20px 0 0;">Este código es de un solo uso y vence en 15 minutos.</p>{_bloque_enlaces_html(enlaces)}
        <p style="color: #999999; font-size: 13px; margin: 8px 0 0;">Si no solicitaste este código, puedes ignorar este correo.</p>
    </div>
</div>'''


def _correo_credenciales_html(user, password, enlace=None):
    bloque_enlace = ''
    if enlace:
        bloque_enlace = f'''
        <p style="color: #555555; font-size: 15px; margin: 20px 0 10px;">También puedes definir tu propia contraseña con este enlace (vence en 30 minutos y sirve una sola vez):</p>
        <p style="margin: 0 0 12px;">
            <a href="{enlace}" style="display: inline-block; background: #b80003; color: #ffffff; text-decoration: none; font-size: 15px; font-weight: 700; padding: 12px 22px; border-radius: 8px;">Crear mi contraseña</a>
        </p>
        <p style="word-break: break-all; font-size: 12px; color: #940003; margin: 0;">{enlace}</p>'''
    return f'''<div style="font-family: Arial, Helvetica, sans-serif; max-width: 520px; margin: 0 auto; border: 1px solid #e5e5e5; border-top: 6px solid #b80003; border-radius: 8px; overflow: hidden; background: #ffffff;">
    <div style="padding: 28px 32px;">
        <h2 style="color: #b80003; margin: 0 0 12px; font-size: 20px; text-align: center;">Tu cuenta de acceso</h2>
        <p style="color: #555555; font-size: 16px; margin: 0 0 16px;">Se creó tu cuenta en el Sistema de Gestión de Requerimientos de la Municipalidad de La Serena.</p>
        <p style="color: #555555; font-size: 16px; margin: 0 0 4px;"><strong>Usuario:</strong> {user.get_username()}</p>
        <p style="color: #555555; font-size: 16px; margin: 0 0 8px;"><strong>Contraseña:</strong></p>
        <div style="font-family: 'Courier New', monospace; font-size: 22px; font-weight: 700; color: #940003; background: #f6dddd; border: 1px solid #b80003; border-radius: 8px; padding: 14px 12px; text-align: center; word-break: break-all;">{password}</div>
        <p style="color: #777777; font-size: 14px; margin: 16px 0 0;">Ya puedes iniciar sesión con estos datos.</p>{bloque_enlace}
        <p style="color: #999999; font-size: 13px; margin: 16px 0 0;">Si no reconoces esta cuenta, ignora este correo.</p>
    </div>
</div>'''


def enviar_correo_credenciales(user, password, request=None):
    """Envía al usuario su nombre de usuario, la contraseña y un enlace para cambiarla."""
    if not user.email:
        return False
    enlace = construir_enlace_recuperacion(user, request=request)
    mensaje = EmailMultiAlternatives(
        'Tu cuenta de acceso - SGR La Serena',
        f'Se creó tu cuenta. Usuario: {user.get_username()}. Contraseña: {password}. '
        f'Ya puedes iniciar sesión. También puedes definir tu propia contraseña aquí: {enlace} '
        f'(vence en 30 minutos y sirve una sola vez).',
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
    )
    mensaje.attach_alternative(_correo_credenciales_html(user, password, enlace), 'text/html')
    mensaje.send(fail_silently=False)
    registrar_evento('Credenciales enviadas por correo', request=request, user=user)
    return True


def construir_enlace_recuperacion(user, request=None):
    """Enlace absoluto con token firmado para restablecer la contraseña."""
    uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
    token = token_generator.make_token(user)
    ruta = reverse('restablecer_contrasena', kwargs={'uidb64': uidb64, 'token': token})
    if request is not None:
        return request.build_absolute_uri(ruta)
    return ruta


def construir_enlaces_recuperacion_android(user, request=None):
    """Construye enlaces Android y web con el mismo token."""
    uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
    token = token_generator.make_token(user)
    ruta = reverse('restablecer_contrasena', kwargs={'uidb64': uidb64, 'token': token})
    enlace_web = request.build_absolute_uri(ruta) if request is not None else ruta
    enlace_android = f'{settings.ANDROID_RECOVERY_DEEP_LINK}?{urlencode({"uid": uidb64, "token": token})}'
    ruta_apertura = reverse('api_password_reset_open') + '?' + urlencode({
        'uid': uidb64,
        'token': token,
    })
    enlace_apertura = request.build_absolute_uri(ruta_apertura) if request is not None else ruta_apertura
    return enlace_android, enlace_web, enlace_apertura


def usuario_desde_uidb64(uidb64):
    User = get_user_model()
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        return User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        return None


def finalizar_recuperacion(user, form, request=None):
    """Guarda la contraseña y deja la cuenta lista para volver a iniciar sesión."""
    form.save()
    if not user.is_active:
        user.is_active = True
        user.save(update_fields=['is_active'])
        registrar_evento('Cuenta reactivada tras recuperación', request=request, user=user)
    perfil = obtener_perfil(user)
    cambios = []
    if perfil.recuperacion_en_curso:
        perfil.recuperacion_en_curso = False
        cambios.append('recuperacion_en_curso')
    if perfil.debe_cambiar_contrasena:
        perfil.debe_cambiar_contrasena = False
        cambios.append('debe_cambiar_contrasena')
    if cambios:
        perfil.save(update_fields=cambios)
    registrar_evento('Contraseña recuperada', request=request, user=user)


def emitir_codigo(user, purpose, request=None, enlaces=None):
    profile = obtener_perfil(user)
    now = timezone.now()
    if not _rate_limit_ip(request, 'otp-ip', limite=50):
        registrar_evento('OTP limitado por IP', request=request, user=user)
        return False
    if profile.bloqueado_hasta and profile.bloqueado_hasta > now:
        return False
    if (
        profile.ultimo_envio_codigo
        and now - profile.ultimo_envio_codigo < OTP_RESEND_DELAY
    ):
        return False

    if purpose == SecurityProfile.PURPOSE_RESET:
        window_start = profile.ventana_recuperacion_inicio
        if window_start and now - window_start < RECOVERY_WINDOW:
            if profile.envios_recuperacion >= RECOVERY_MAX_PER_HOUR:
                registrar_evento('Recuperación limitada (3 por hora)', request=request, user=user)
                return False
        else:
            profile.envios_recuperacion = 0
            profile.ventana_recuperacion_inicio = now
        profile.envios_recuperacion += 1

    code = f'{secrets.randbelow(1_000_000):06d}'
    previous_expired = (
        not profile.fecha_codigo
        or profile.tipo_codigo != purpose
        or now - profile.fecha_codigo >= OTP_TTL
    )
    profile.codigo_verificacion = make_password(code)
    profile.tipo_codigo = purpose
    profile.fecha_codigo = now
    if previous_expired:
        profile.intentos_verificacion = 0
    profile.bloqueado_hasta = None
    profile.ultimo_envio_codigo = now
    profile.save(update_fields=[
        'codigo_verificacion', 'tipo_codigo', 'fecha_codigo',
        'intentos_verificacion', 'bloqueado_hasta', 'ultimo_envio_codigo',
        'envios_recuperacion', 'ventana_recuperacion_inicio',
    ])

    subjects = {
        SecurityProfile.PURPOSE_VERIFY: 'Verifica tu correo - SGR La Serena',
        SecurityProfile.PURPOSE_RESET: 'Recupera tu contraseña - SGR La Serena',
        SecurityProfile.PURPOSE_CHANGE: 'Confirma el cambio de contraseña - SGR La Serena',
        SecurityProfile.PURPOSE_LOGIN: 'Código de inicio de sesión - SGR La Serena',
    }
    mensaje = EmailMultiAlternatives(
        subjects[purpose],
        f'Tu código de seguridad es {code}. Vence en 15 minutos y solo puede utilizarse una vez.'
        f'{_texto_enlaces(enlaces)}',
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
    )
    mensaje.attach_alternative(_correo_html(purpose, code, enlaces=enlaces), 'text/html')
    mensaje.send(fail_silently=False)
    registrar_evento(
        f'Código OTP enviado ({purpose})', request=request, user=user,
        identificador_objetivo=str(user.pk),
    )
    return True


def validar_codigo(profile, code, purpose, request=None):
    now = timezone.now()
    if profile.bloqueado_hasta and profile.bloqueado_hasta > now:
        registrar_evento('OTP bloqueado', request=request, user=profile.user)
        return 'blocked', max(1, int((profile.bloqueado_hasta - now).total_seconds() // 60) + 1)

    expired = (
        not profile.fecha_codigo
        or now - profile.fecha_codigo >= OTP_TTL
        or profile.tipo_codigo != purpose
        or not profile.codigo_verificacion
    )
    if expired:
        registrar_evento('OTP vencido o no válido', request=request, user=profile.user)
        return 'expired', 0

    if not check_password(code, profile.codigo_verificacion):
        profile.intentos_verificacion += 1
        if profile.intentos_verificacion >= OTP_MAX_ATTEMPTS:
            profile.bloqueado_hasta = now + LOCK_DURATION
        profile.save(update_fields=['intentos_verificacion', 'bloqueado_hasta'])
        registrar_evento('OTP incorrecto', request=request, user=profile.user)
        return 'invalid', max(0, OTP_MAX_ATTEMPTS - profile.intentos_verificacion)

    profile.codigo_verificacion = ''
    profile.tipo_codigo = ''
    profile.fecha_codigo = None
    profile.intentos_verificacion = 0
    profile.bloqueado_hasta = None
    profile.save(update_fields=[
        'codigo_verificacion', 'tipo_codigo', 'fecha_codigo',
        'intentos_verificacion', 'bloqueado_hasta',
    ])
    return 'valid', OTP_MAX_ATTEMPTS


def _account_identifier(username):
    source = f'account:{str(username or "").strip().lower()}'.encode()
    return hmac.new(settings.SECRET_KEY.encode(), source, hashlib.sha256).hexdigest()


def _ip_identifier(ip_address):
    source = f'ip:{ip_address or "unknown"}'.encode()
    return hmac.new(settings.SECRET_KEY.encode(), source, hashlib.sha256).hexdigest()


def _rate_limit_ip(request, prefijo, limite=20, ventana=3600):
    """Límite por IP para emisión de OTP/enlaces (además del límite por cuenta)."""
    if request is None:
        return True
    ip = request.META.get('REMOTE_ADDR')
    if not ip:
        return True
    key = f'{prefijo}:{_ip_identifier(ip)}'
    usados = cache.get(key, 0)
    if usados >= limite:
        return False
    cache.set(key, usados + 1, ventana)
    return True


def permitir_solicitud_recuperacion(request, limite=10, ventana=3600):
    """Límite por IP para solicitudes de recuperación (web y API).

    Evita usar el formulario como amplificador de correo o agotar el flujo de
    cuentas. El límite por cuenta sigue aplicando en `emitir_codigo`.
    """
    return _rate_limit_ip(request, 'recovery-ip', limite=limite, ventana=ventana)


def _identifiers(username, ip_address):
    return [_account_identifier(username), _ip_identifier(ip_address)]


def login_bloqueado(username, ip_address):
    now = timezone.now()
    locked_minutes = 0
    for attempt in LoginAttempt.objects.filter(
        identificador__in=_identifiers(username, ip_address),
    ):
        if attempt.bloqueado_hasta and attempt.bloqueado_hasta > now:
            remaining = int((attempt.bloqueado_hasta - now).total_seconds() // 60) + 1
            locked_minutes = max(locked_minutes, remaining)
    return max(1, locked_minutes) if locked_minutes else 0


def registrar_login_fallido(username, ip_address):
    now = timezone.now()
    remaining = LOGIN_MAX_ATTEMPTS
    for identifier in _identifiers(username, ip_address):
        attempt, _ = LoginAttempt.objects.get_or_create(identificador=identifier)
        if attempt.bloqueado_hasta and attempt.bloqueado_hasta <= now:
            attempt.intentos = 0
            attempt.bloqueado_hasta = None
        attempt.intentos += 1
        if attempt.intentos >= LOGIN_MAX_ATTEMPTS:
            attempt.bloqueado_hasta = now + LOCK_DURATION
        attempt.save(update_fields=['intentos', 'bloqueado_hasta', 'actualizado_en'])
        remaining = min(remaining, max(0, LOGIN_MAX_ATTEMPTS - attempt.intentos))
    return remaining


def limpiar_intentos_login(username, ip_address):
    LoginAttempt.objects.filter(
        identificador__in=_identifiers(username, ip_address),
    ).delete()