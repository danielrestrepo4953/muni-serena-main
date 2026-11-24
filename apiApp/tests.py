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
