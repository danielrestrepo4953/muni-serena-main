import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Carga de variables de entorno desde el archivo .env (nunca se sube al repo).
load_dotenv(BASE_DIR / '.env')

# DEV_MODE se lee primero y por defecto es seguro (False). DEBUG solo queda True
# si DEV_MODE lo habilita explícitamente o DJANGO_DEBUG se fija en el .env.
DEV_MODE = os.getenv('DEV_MODE', 'False').strip().lower() in ('1', 'true', 'yes', 'on')
DEBUG = os.getenv('DJANGO_DEBUG', 'True' if DEV_MODE else 'False').strip().lower() in ('1', 'true', 'yes', 'on')
SECRET_KEY = os.getenv('DJANGO_SECRET_KEY')
if not SECRET_KEY:
    if not DEV_MODE:
        raise ImproperlyConfigured('Configura DJANGO_SECRET_KEY en producción.')
    SECRET_KEY = 'django-insecure-muni-serena-development-only'
if not DEV_MODE and SECRET_KEY.startswith('cambia-esta-clave-'):
    raise ImproperlyConfigured('Reemplaza la clave de ejemplo por DJANGO_SECRET_KEY de producción.')

ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv('DJANGO_ALLOWED_HOSTS', '127.0.0.1,localhost').split(',')
    if host.strip()
]

# Proxies de confianza para X-Forwarded-For. Solo si la conexión TCP viene de
# uno de estos hosts se usa el último salto de la cabecera.
TRUSTED_PROXY_IPS = [
    ip.strip()
    for ip in os.getenv('TRUSTED_PROXY_IPS', '127.0.0.1,::1').split(',')
    if ip.strip()
]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'gestion_institucional',
    'ficha_desempeno',
    'ActividadesApp',
    'agenda_colectiva',
    'atencion_social',
    'evidenciasApp',
    'configurarMetasApp',
    'auditoriaApp.apps.AuditoriaappConfig',
    'resumenAlcaldeApp',
    'loginApp.apps.LoginappConfig',
    'usuariosCRUDApp',
    'rolCRUDApp',
    'catalogosApp',
    'atencionCiudadanaApp',
    'vecinosApp',
    'reportesApp',
    'correspondenciaApp',
    'calendarioApp',
    'apiApp',
    'calificacionesApp',
    'gestorPeriodosApp',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'sgr_project.forwarded_ip.XForwardedForMiddleware',
    'sgr_project.security_headers.SecurityHeadersMiddleware',
    'sgr_project.method_restriction.HttpMethodRestrictionMiddleware',
    'sgr_project.admin_access.AdminAccessMiddleware',
    'sgr_project.session_timeout.SessionMiddlewareConConsulta',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'auditoriaApp.middleware.AuditContextMiddleware',
    'loginApp.middleware.VerifiedAccountMiddleware',
    'django.contrib.auth.middleware.LoginRequiredMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'sgr_project.session_timeout.SessionIdleTimeoutMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'sgr_project.urls'
CSRF_FAILURE_VIEW = 'apiApp.csrf.fallo_csrf'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, 'templates')],  # Carpeta global de templates
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'rolCRUDApp.context_processors.navigation_modules',
                'loginApp.context_processors.contexto_delegacion',
                'sgr_project.context_processors.session_idle',
            ],
        },
    },
]

WSGI_APPLICATION = 'sgr_project.wsgi.application'

# Base de datos relacional. Por defecto MySQL/MariaDB administrado con phpMyAdmin.
# Todos los valores se toman del archivo .env. DB_ENGINE=sqlite permite una
# simulación local rápida sin servidor MySQL.
DB_ENGINE = os.getenv('DB_ENGINE', 'sqlite' if DEV_MODE else 'mysql').strip().lower()

if DB_ENGINE == 'sqlite':
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.mysql',
            'NAME': os.getenv('DB_NAME', 'sgr_laserena'),
            'USER': os.getenv('DB_USER', 'sgr_user'),
            'PASSWORD': os.getenv('DB_PASSWORD', ''),
            'HOST': os.getenv('DB_HOST', '127.0.0.1'),
            'PORT': os.getenv('DB_PORT', '3306'),
            'OPTIONS': {
                'charset': 'utf8mb4',
                'init_command': "SET sql_mode='STRICT_TRANS_TABLES'",
            },
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 12}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
    {'NAME': 'loginApp.validators.PasswordComplexityValidator'},
]
# Argon2id con parámetros explícitos (OWASP/NIST); PBKDF2 SHA256 queda solo
# para hashes legacy y se re-hashea al siguiente login. SHA1 fue retirado.
PASSWORD_HASHERS = [
    'sgr_project.hashers.SgrArgon2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
]
AUTHENTICATION_BACKENDS = ['loginApp.backends.VerifiedModelBackend']

EMAIL_BACKEND = os.getenv(
    'EMAIL_BACKEND',
    'django.core.mail.backends.console.EmailBackend' if DEV_MODE else 'django.core.mail.backends.smtp.EmailBackend',
)
if not DEV_MODE and EMAIL_BACKEND in {
    'django.core.mail.backends.console.EmailBackend',
    'django.core.mail.backends.filebased.EmailBackend',
}:
    raise ImproperlyConfigured('Los backends locales de correo solo se permiten con DEV_MODE=True.')
EMAIL_HOST = os.getenv('EMAIL_HOST', '')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '587'))
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', 'True').strip().lower() in ('1', 'true', 'yes', 'on')
EMAIL_USE_SSL = os.getenv('EMAIL_USE_SSL', 'False').strip().lower() in ('1', 'true', 'yes', 'on')
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
EMAIL_TIMEOUT = int(os.getenv('EMAIL_TIMEOUT', '10'))
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', EMAIL_HOST_USER or 'sgr@localhost')

LANGUAGE_CODE = 'es-cl'
TIME_ZONE = 'America/Santiago'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATICFILES_DIRS = [
    os.path.join(BASE_DIR, 'static'),  # Carpeta global para Bootstrap local
]
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')  # Destino de collectstatic en EC2

MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')  # Archivos cargados por los usuarios (evidencias)

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'perfil'
LOGOUT_REDIRECT_URL = 'login'


def _env_bool(name, default):
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ('1', 'true', 'yes', 'on')


# HTTPS: en producción los controles se fuerzan aunque el .env intente
# desactivarlos. Se considera producción segura cuando DEV_MODE=False o cuando
# DEBUG=False (una instancia expuesta nunca debe quedar en modo desarrollo).
# ENFORCE_SECURE_PRODUCTION=False es la única excepción deliberada, pensada solo
# para una ventana de mantenimiento mientras se instala el certificado.
PRODUCCION_SEGURA = _env_bool(
    'ENFORCE_SECURE_PRODUCTION',
    (not DEV_MODE) or (not DEBUG),
)
if PRODUCCION_SEGURA:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = max(
        int(os.getenv('SECURE_HSTS_SECONDS', '31536000')),
        31536000,
    )
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
else:
    SESSION_COOKIE_SECURE = _env_bool('SESSION_COOKIE_SECURE', False)
    CSRF_COOKIE_SECURE = _env_bool('CSRF_COOKIE_SECURE', False)
    SECURE_SSL_REDIRECT = _env_bool('SECURE_SSL_REDIRECT', False)
    SECURE_HSTS_SECONDS = int(os.getenv('SECURE_HSTS_SECONDS', '0'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = _env_bool('SECURE_HSTS_INCLUDE_SUBDOMAINS', False)
SECURE_HSTS_PRELOAD = _env_bool('SECURE_HSTS_PRELOAD', False)
SECURE_REFERRER_POLICY = 'same-origin'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'
# Minimiza RUT, teléfono, dirección y correo en respuestas de la API.
API_MASK_PII = _env_bool('API_MASK_PII', PRODUCCION_SEGURA)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
# Archivos subidos: propietario de la app y sin permisos de ejecución.
FILE_UPLOAD_PERMISSIONS = 0o640
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o750
CSRF_COOKIE_SAMESITE = 'Lax'
# ISO 27001 / OWASP: la sesión expira a los 10 minutos de inactividad y se
# renueva con cada petición del usuario activo.
SESSION_IDLE_TIMEOUT = int(os.getenv('SESSION_IDLE_TIMEOUT', '600'))
SESSION_COOKIE_AGE = min(
    int(os.getenv('SESSION_COOKIE_AGE', str(SESSION_IDLE_TIMEOUT))),
    SESSION_IDLE_TIMEOUT,
)
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
CSRF_COOKIE_HTTPONLY = False
# Vigencia del enlace de recuperación de contraseña (segundos; 30 minutos).
PASSWORD_RESET_TIMEOUT = int(os.getenv('PASSWORD_RESET_TIMEOUT', '1800'))
# Esquema Deep Link que se incluye únicamente en los correos solicitados por la API Android.
ANDROID_RECOVERY_DEEP_LINK = os.getenv(
    'ANDROID_RECOVERY_DEEP_LINK', 'sgr://password-reset',
).strip().rstrip('/')
ANDROID_APPLICATION_ID = os.getenv(
    'ANDROID_APPLICATION_ID', 'com.example.proyectointegradomuni',
).strip()
# Passkeys / WebAuthn (requieren un origen HTTPS; con sslip.io no se necesita dominio propio).
PASSKEY_RP_ID = os.getenv('PASSKEY_RP_ID', '').strip()
PASSKEY_RP_NAME = os.getenv('PASSKEY_RP_NAME', 'SGR La Serena').strip()
PASSKEY_ORIGIN = os.getenv('PASSKEY_ORIGIN', '').strip()
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv('DJANGO_CSRF_TRUSTED_ORIGINS', '').split(',')
    if origin.strip()
]
# Apache termina TLS y habla HTTP con Gunicorn. Sin este encabezado Django
# creería que la petición es HTTP y SECURE_SSL_REDIRECT entraría en un bucle.
TRUST_PROXY_SSL_HEADER = _env_bool('TRUST_PROXY_SSL_HEADER', PRODUCCION_SEGURA)
if TRUST_PROXY_SSL_HEADER:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Django Admin: apagado por defecto en producción. Si se habilita, solo se
# permite desde las IP declaradas (por defecto loopback). El middleware
# sgr_project.admin_access.AdminAccessMiddleware aplica esta política.
ENABLE_DJANGO_ADMIN = _env_bool('ENABLE_DJANGO_ADMIN', not PRODUCCION_SEGURA)
ADMIN_ALLOWED_IPS = [
    ip.strip()
    for ip in os.getenv(
        'ADMIN_ALLOWED_IPS',
        '' if not PRODUCCION_SEGURA else '127.0.0.1,::1',
    ).split(',')
    if ip.strip()
]

# Django usa 'error' por defecto para messages.error(), pero Bootstrap espera
# 'alert-danger' (no existe 'alert-error'). Sin este mapeo los mensajes de
# error no saldrian con el estilo rojo.
from django.contrib.messages import constants as messages_constants
MESSAGE_TAGS = {
    messages_constants.ERROR: 'danger',
}

# Logging con redacción de datos sensibles (claves, RUT, correos, tokens).
_LOGS_DIR = BASE_DIR / 'logs'
try:
    _LOGS_DIR.mkdir(parents=True, exist_ok=True)
    _LOG_HANDLERS = ['consola', 'archivo']
except OSError:
    _LOG_HANDLERS = ['consola']

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'filters': {
        'redactar': {'()': 'sgr_project.logging.RedactFilter'},
    },
    'formatters': {
        'detallado': {
            'format': '[{asctime}] {levelname} {name} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'consola': {
            'class': 'logging.StreamHandler',
            'formatter': 'detallado',
            'filters': ['redactar'],
        },
        'archivo': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': _LOGS_DIR / 'django.log',
            'maxBytes': 5 * 1024 * 1024,
            'backupCount': 3,
            'formatter': 'detallado',
            'filters': ['redactar'],
        },
    },
    'root': {
        'handlers': _LOG_HANDLERS,
        'level': 'INFO',
    },
    'loggers': {
        'django': {
            'handlers': _LOG_HANDLERS,
            'level': 'INFO',
            'propagate': False,
        },
        'django.request': {
            'handlers': _LOG_HANDLERS,
            'level': 'ERROR',
            'propagate': False,
        },
    },
}
