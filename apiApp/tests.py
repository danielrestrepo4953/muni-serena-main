import json

from django.test import SimpleTestCase, TestCase

from .views import _enmascarar_correo, _enmascarar_valor


class ApiCsrfHardeningTests(TestCase):
    def test_login_rechaza_formulario_sin_csrf(self):
        response = self.client.post(
            '/api/login/',
            data='username=x&password=y',
            content_type='application/x-www-form-urlencoded',
        )
        self.assertEqual(response.status_code, 415)
        self.assertEqual(response.json()['error'], 'json_required')

    def test_login_rechaza_origen_cruzado(self):
        response = self.client.post(
            '/api/login/',
            data=json.dumps({'username': 'x', 'password': 'y'}),
            content_type='application/json',
            HTTP_ORIGIN='https://evil.example',
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()['error'], 'origin_not_allowed')

    def test_login_json_nativo_sigue_funcionando(self):
        response = self.client.post(
            '/api/login/',
            data=json.dumps({'username': 'no-existe-pentest', 'password': 'x'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['error'], 'invalid_credentials')
        self.assertIn('Origin', response['Vary'])

    def test_reset_rechaza_formulario_sin_csrf(self):
        response = self.client.post(
            '/api/password-reset/request/',
            data='email=x@example.invalid',
            content_type='application/x-www-form-urlencoded',
        )
        self.assertEqual(response.status_code, 415)

    def test_reset_rechaza_origen_cruzado(self):
        response = self.client.post(
            '/api/password-reset/request/',
            data=json.dumps({'email': 'x@example.invalid'}),
            content_type='application/json',
            HTTP_ORIGIN='https://evil.example',
        )
        self.assertEqual(response.status_code, 403)

    def test_reset_json_nativo_responde_generico(self):
        response = self.client.post(
            '/api/password-reset/request/',
            data=json.dumps({'email': 'nadie@example.invalid'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['ok'])

    def test_reset_permite_mismo_origen(self):
        response = self.client.post(
            '/api/password-reset/request/',
            data=json.dumps({'email': 'nadie@example.invalid'}),
            content_type='application/json',
            HTTP_ORIGIN='http://testserver',
        )
        self.assertEqual(response.status_code, 200)

    def test_confirmar_y_verificar_tambien_exigen_json(self):
        for ruta in ('/api/password-reset/verify/', '/api/password-reset/confirm/'):
            with self.subTest(ruta=ruta):
                response = self.client.post(
                    ruta,
                    data='email=x@example.invalid',
                    content_type='application/x-www-form-urlencoded',
                )
                self.assertEqual(response.status_code, 415)


class PiiMaskingTests(SimpleTestCase):
    def test_enmascara_rut_y_telefono(self):
        self.assertEqual(_enmascarar_valor('12345678-5'), '******78-5')
        self.assertEqual(_enmascarar_valor('+56912345678'), '********5678')
        self.assertEqual(_enmascarar_valor(''), '')

    def test_enmascara_correo(self):
        self.assertEqual(_enmascarar_correo('ana@example.org'), 'a***@example.org')
        self.assertEqual(_enmascarar_correo('sin-arroba'), '******roba')


class PermisosMovilesTests(TestCase):
    def test_permiso_web_no_otorga_acceso_movil_y_se_puede_revocar(self):
        from django.contrib.auth import get_user_model

        from loginApp.security import obtener_perfil
        from rolCRUDApp.models import RolPermiso, UserRole, permiso, rol

        usuario = get_user_model().objects.create_user(username='prueba-movil')
        perfil = obtener_perfil(usuario)
        perfil.correo_verificado = True
        perfil.save(update_fields=['correo_verificado'])
        rol_prueba = rol.objects.create(nombre='Prueba móvil', descripcion='Rol de pruebas')
        UserRole.objects.create(user=usuario, rol=rol_prueba)
        RolPermiso.objects.create(rol=rol_prueba, permiso=permiso.objects.get(codigo='agenda.view'))
        self.client.force_login(usuario)

        self.assertEqual(self.client.get('/api/tubo/').status_code, 403)
        self.assertEqual(self.client.get('/api/me/').json()['mobile_permissions'], [])

        asignacion = RolPermiso.objects.create(
            rol=rol_prueba, permiso=permiso.objects.get(codigo='movil.tubo'),
        )
        self.assertEqual(self.client.get('/api/tubo/').status_code, 200)
        self.assertEqual(self.client.get('/api/me/').json()['mobile_permissions'], ['movil.tubo'])

        asignacion.activo = False
        asignacion.save(update_fields=['activo'])
        self.assertEqual(self.client.get('/api/tubo/').status_code, 403)

    def test_archivo_de_evidencia_exige_permiso_ademas_del_territorio(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from django.contrib.auth import get_user_model
        from django.test import override_settings

        from evidenciasApp.models import Evidencia
        from gestion_institucional.models import Delegacion
        from rolCRUDApp.models import UserRole, permiso, rol

        delegacion = Delegacion.objects.create(nombre='Territorio de prueba', direccion='Calle 123')
        usuario = get_user_model().objects.create_user(username='lector-archivo')
        perfil = usuario.security_profile
        perfil.delegacion = delegacion
        perfil.correo_verificado = True
        perfil.save(update_fields=['delegacion', 'correo_verificado'])
        rol_prueba = rol.objects.create(nombre='Rol lector', descripcion='Prueba de acceso a archivos')
        UserRole.objects.create(user=usuario, rol=rol_prueba)
        Evidencia.objects.create(
            titulo='Prueba documental', responsable='Persona de prueba',
            delegacion=delegacion, imagen='evidencia.pdf',
        )
        self.client.force_login(usuario)

        with TemporaryDirectory() as directorio, override_settings(MEDIA_ROOT=directorio):
            Path(directorio, 'evidencia.pdf').write_bytes(b'%PDF prueba')
            self.assertEqual(self.client.get('/media/evidencia.pdf').status_code, 404)
            rol_prueba.permisos.add(permiso.objects.get(codigo='evidencias.view'))
            self.assertEqual(self.client.get('/media/evidencia.pdf').status_code, 200)
