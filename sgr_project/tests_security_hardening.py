import os
import re
import stat
import tempfile
import unittest
from io import StringIO
from pathlib import Path
import unittest.mock as mock

from django.apps import apps
from django.core.management import call_command
from django.test import TestCase, override_settings

from gestion_institucional.models import Delegacion
from loginApp.management.commands.rotar_clave_cifrado import MODELOS
from sgr_project.crypto import huella_rut
from sgr_project.fields import EncryptedCharField, EncryptedTextField
from vecinosApp.models import Vecino


class SecurityHardeningTests(TestCase):
    def test_trace_es_rechazado(self):
        response = self.client.trace('/login/')
        self.assertEqual(response.status_code, 405)
        self.assertIn('GET', response['Allow'])

    @override_settings(ENABLE_DJANGO_ADMIN=False)
    def test_admin_oculto_cuando_esta_deshabilitado(self):
        self.assertEqual(self.client.get('/admin/').status_code, 404)
        self.assertEqual(self.client.get('/admin/login/').status_code, 404)

    @override_settings(
        ENABLE_DJANGO_ADMIN=True,
        ADMIN_ALLOWED_IPS=['203.0.113.10'],
    )
    def test_admin_no_se_registra_fuera_de_debug(self):
        # test_settings usa DEBUG=False: la ruta no debe existir aunque se
        # intente habilitar el admin por configuración.
        response = self.client.get(
            '/admin/login/',
            REMOTE_ADDR='203.0.113.10',
        )
        self.assertEqual(response.status_code, 404)

    def test_login_no_se_cachea_y_tiene_cabeceras(self):
        response = self.client.get('/login/')
        self.assertIn('no-store', response['Cache-Control'])
        self.assertIn("img-src 'self'", response['Content-Security-Policy'])
        self.assertIn('payment=()', response['Permissions-Policy'])

    def test_csp_usa_nonce_y_no_permite_inline(self):
        response = self.client.get('/login/')
        csp = response['Content-Security-Policy']
        self.assertNotIn("'unsafe-inline'", csp)
        coincidencia = re.search(r"'nonce-([^']+)'", csp)
        self.assertIsNotNone(coincidencia)
        nonce = coincidencia.group(1)
        self.assertIn(f'name="csp-nonce" content="{nonce}"', response.content.decode())

    def test_argon2_tiene_parametros_fuertes(self):
        # test_settings usa MD5 para acelerar la suite; aquí se validan los
        # parámetros del hasher que usa producción.
        from sgr_project.hashers import SgrArgon2PasswordHasher

        self.assertEqual(SgrArgon2PasswordHasher.algorithm, 'argon2')
        self.assertGreaterEqual(SgrArgon2PasswordHasher.memory_cost, 19456)
        self.assertGreaterEqual(SgrArgon2PasswordHasher.time_cost, 2)
        self.assertGreaterEqual(SgrArgon2PasswordHasher.parallelism, 1)

    def test_plantillas_no_tienen_inline_styles_ni_handlers(self):
        import re
        from pathlib import Path

        from django.conf import settings

        root = Path(settings.BASE_DIR)
        patron = re.compile(
            r"\sstyle=|on(?:click|change|submit|load|error|input|blur|focus|keyup|keydown)="
            r"|<script>|<style>",
            re.IGNORECASE,
        )
        infracciones = []
        plantillas = list(root.glob('templates/**/*.html')) + list(
            root.glob('*/templates/**/*.html')
        )
        for ruta in plantillas:
            for numero, linea in enumerate(ruta.read_text(encoding='utf-8').splitlines(), 1):
                if patron.search(linea):
                    infracciones.append(f'{ruta.relative_to(root)}:{numero}')
        self.assertEqual(infracciones, [])

    def test_api_no_se_cachea(self):
        response = self.client.get('/api/me/')
        self.assertEqual(response.status_code, 401)
        self.assertIn('no-store', response['Cache-Control'])

    def test_security_txt_publico(self):
        response = self.client.get('/.well-known/security.txt')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Contact:', response.content.decode())
        self.assertIn('Canonical:', response.content.decode())

    def test_robots_txt_publico(self):
        response = self.client.get('/robots.txt')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Disallow: /', response.content.decode())


class KeyRotationCoverageTests(TestCase):
    def test_todos_los_campos_cifrados_estan_en_la_rotacion(self):
        cubiertos = {
            (entrada['modelo'], campo)
            for entrada in MODELOS
            for campo in entrada['campos']
        }
        faltantes = []
        for model in apps.get_models():
            for field in model._meta.get_fields():
                if isinstance(field, (EncryptedCharField, EncryptedTextField)):
                    if (model, field.name) not in cubiertos:
                        faltantes.append(f'{model._meta.label}.{field.name}')
        self.assertEqual(faltantes, [])


class KeyRotationIntegrationTests(TestCase):
    @unittest.skipIf(os.name == 'nt', 'Los permisos POSIX 0600 no aplican en Windows.')
    def test_rota_campos_cifrados_y_guarda_la_clave_antes(self):
        delegacion = Delegacion.objects.create(
            nombre='Delegación Rotación',
            encargado='Encargado Rotación',
            direccion='Calle Rotación 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        vecino = Vecino.objects.create(
            nombre='Vecino Rotación',
            rut='12.345.678-5',
            direccion='Calle Vecino 2',
            telefono='+56912345678',
            territorio=delegacion,
        )
        clave_anterior = os.getenv('FIELD_ENCRYPTION_KEY') or ''

        with tempfile.TemporaryDirectory() as directorio:
            ruta = Path(directorio) / 'field_encryption.key'
            call_command('rotar_clave_cifrado', output=str(ruta), stdout=StringIO())

            self.assertTrue(ruta.exists())
            self.assertEqual(stat.S_IMODE(ruta.stat().st_mode), 0o600)
            clave_nueva = ruta.read_text().strip()
            self.assertTrue(clave_nueva)
            self.assertNotEqual(clave_nueva, clave_anterior)

            with mock.patch.dict(os.environ, {'FIELD_ENCRYPTION_KEY': clave_nueva}):
                vecino.refresh_from_db()
                self.assertEqual(vecino.rut, '12.345.678-5')
                self.assertEqual(vecino.telefono, '+56912345678')
                self.assertEqual(vecino.rut_hash, huella_rut('12.345.678-5'))
