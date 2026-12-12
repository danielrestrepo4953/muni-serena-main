import os
from secrets import token_urlsafe
from unittest.mock import patch

with patch.dict(os.environ, {'DJANGO_SECRET_KEY': token_urlsafe(64)}):
    from .settings import *


# Entorno de pruebas: sin redirecciones HTTPS ni cookies Secure para poder usar
# el cliente de Django sobre http://testserver.
DEV_MODE = True
PRODUCCION_SEGURA = False
ENFORCE_SECURE_PRODUCTION = False
DEBUG = False
ALLOWED_HOSTS = ['testserver', 'localhost', '127.0.0.1']

SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
TRUST_PROXY_SSL_HEADER = False
SECURE_PROXY_SSL_HEADER = None

ENABLE_DJANGO_ADMIN = True
ADMIN_ALLOWED_IPS = []

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
