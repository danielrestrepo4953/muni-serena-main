import time

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


User = get_user_model()


class SessionIdleTimeoutTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='sesionidle', email='sesionidle@example.org',
            password='Municipal@2026Segura',
        )
        self.user.security_profile.correo_verificado = True
        self.user.security_profile.save(update_fields=['correo_verificado'])
        self.client.force_login(self.user)

    def test_cierra_sesion_tras_inactividad(self):
        session = self.client.session
        session['last_activity'] = time.time() - settings.SESSION_IDLE_TIMEOUT - 1
        session.save()

        response = self.client.get(reverse('perfil'))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith('/login/'))
        self.assertIn('next=', response.url)
        self.assertIn('inactividad=1', response.url)
        self.assertIn('minutos=', response.url)

    def test_login_muestra_marcador_de_inactividad(self):
        self.client.logout()

        response = self.client.get('/login/?inactividad=1&minutos=10')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-inactividad="1"')
        self.assertContains(response, 'data-inactividad-minutos="10"')

    def test_base_expone_minutos_de_inactividad(self):
        response = self.client.get(reverse('perfil'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-session-idle-minutes="10"')

    def test_actividad_renueva_la_sesion(self):
        session = self.client.session
        session['last_activity'] = time.time() - 30
        session.save()

        response = self.client.get(reverse('perfil'))

        self.assertEqual(response.status_code, 200)
        self.assertGreater(
            self.client.session['last_activity'],
            time.time() - 5,
        )

    def test_latido_de_actividad_renueva_la_marca_de_inactividad(self):
        session = self.client.session
        session['last_activity'] = time.time() - 300
        session.save()

        response = self.client.get(
            reverse('mantener_sesion'),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['ok'])
        self.assertGreater(response.json()['restante_ms'], 590000)
        self.assertGreater(
            self.client.session['last_activity'],
            time.time() - 5,
        )
        self.assertEqual(self.client.get(reverse('perfil')).status_code, 200)

    def test_consultar_vigencia_no_renueva_la_inactividad(self):
        anterior = time.time() - 300
        session = self.client.session
        session['last_activity'] = anterior
        session.save()

        response = self.client.get(reverse('mantener_sesion'), {'estado': '1'})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['ok'])
        self.assertGreater(response.json()['restante_ms'], 290000)
        self.assertLessEqual(response.json()['restante_ms'], 300000)
        self.assertEqual(self.client.session['last_activity'], anterior)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertNotIn(settings.SESSION_COOKIE_NAME, response.cookies)

    def test_consultar_vigencia_expirada_devuelve_401(self):
        session = self.client.session
        session['last_activity'] = time.time() - settings.SESSION_IDLE_TIMEOUT - 1
        session.save()

        response = self.client.get(
            reverse('mantener_sesion'), {'estado': '1'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['error'], 'session_expired')

    def test_latido_de_actividad_requiere_autenticacion(self):
        self.client.logout()

        response = self.client.get(reverse('mantener_sesion'))

        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response.url)
