import json
import re
from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO
from urllib.parse import parse_qs, urlparse

import pyotp

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core import mail
from django.core.mail import send_mail
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from agenda_colectiva.models import Compromiso
from auditoriaApp.models import RegistroAuditoria
from configurarMetasApp.models import Periodo
from ficha_desempeno.models import Funcionario
from gestion_institucional.models import Delegacion
from rolCRUDApp.decorators import user_has_role_permission
from rolCRUDApp.models import UserRole, permiso, rol
from .context_processors import contexto_delegacion
from .models import LoginAttempt, PasskeyCredential, SecurityProfile
from .security import emitir_codigo, login_bloqueado

User = get_user_model()


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class SecurityFlowTests(TestCase):
    password = 'Municipal@2026Segura'

    def setUp(self):
        mail.outbox.clear()
        self.user = User.objects.create_user(
            username='usuario_prueba',
            email='usuario@example.org',
            password=self.password,
        )
        self.profile = self.user.security_profile
        self.profile.correo_verificado = True
        self.profile.save(update_fields=['correo_verificado'])

    @staticmethod
    def get_code(email_message=None):
        email_message = email_message or mail.outbox[-1]
        match = re.search(r'\b(\d{6})\b', email_message.body)
        if not match:
            raise AssertionError('El correo no contiene un OTP de seis dígitos.')
        return match.group(1)

    @staticmethod
    def get_reset_link(email_message=None):
        email_message = email_message or mail.outbox[-1]
        match = re.search(r'https?://\S+/login/recuperar/\S+', email_message.body)
        if not match:
            raise AssertionError('El correo no contiene un enlace de recuperación.')
        return match.group(0)

    def test_login_acepta_usuario_correo_o_rut(self):
        self.profile.rut = '12345678-5'
        self.profile.save()
        for identificador in ('12345678-5', '12.345.678-5', '123456785', self.user.email):
            with self.subTest(identificador=identificador):
                self.client.logout()
                respuesta = self.client.post('/login/', {
                    'username': identificador,
                    'password': self.password,
                })
                self.assertEqual(respuesta.status_code, 302)
                self.assertEqual(respuesta['Location'], '/login/perfil/')

    def test_login_success_and_session_token_rotation(self):
        response = self.client.post('/login/', {
            'username': self.user.username,
            'password': self.password,
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/login/perfil/')
        self.assertTrue(self.client.session.get('session_token'))
        first_token = self.client.session['session_token']

        self.client.post('/login/', {
            'username': self.user.username,
            'password': self.password,
        })

        self.assertNotEqual(first_token, self.client.session['session_token'])
        self.assertTrue(RegistroAuditoria.objects.filter(evento='Login exitoso').exists())

    def test_api_me_returns_user_groups_and_application_roles(self):
        group = Group.objects.create(name='Android testers')
        self.user.groups.add(group)
        application_role = rol.objects.create(
            nombre='Supervisor móvil',
            descripcion='Rol para probar la API móvil',
            tipo_rol='supervisor',
        )
        UserRole.objects.create(user=self.user, rol=application_role)
        self.client.force_login(self.user)

        response = self.client.get('/api/me/')

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload['ok'])
        self.assertEqual(payload['user']['id'], self.user.pk)
        self.assertEqual(payload['user']['username'], self.user.username)
        self.assertEqual(payload['user']['roles'], [{'id': group.pk, 'name': group.name}])
        self.assertEqual(payload['user']['application_roles'][0]['name'], application_role.nombre)

    def test_api_me_requires_authentication(self):
        response = self.client.get('/api/me/')

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {'ok': False, 'error': 'authentication_required'})

    def test_registration_requires_valid_otp_before_activation(self):
        self.user.is_superuser = True
        self.user.is_staff = True
        self.user.save(update_fields=['is_superuser', 'is_staff'])
        self.client.force_login(self.user)

        response = self.client.post('/login/registro/', {
            'username': 'cuenta_nueva',
            'email': 'nueva@example.org',
            'password1': 'SGR@2026Seguridad',
            'password2': 'SGR@2026Seguridad',
        })
        self.assertRedirects(response, '/login/verificar-correo/')
        user = User.objects.get(username='cuenta_nueva')
        self.assertFalse(user.is_active)
        self.assertFalse(user.security_profile.correo_verificado)
        code = self.get_code()

        response = self.client.post('/login/verificar-correo/', {'code': code})

        user.refresh_from_db()
        user.security_profile.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/login/')
        self.assertTrue(user.is_active)
        self.assertTrue(user.security_profile.correo_verificado)
        self.assertEqual(user.security_profile.codigo_verificacion, '')
        self.assertTrue(RegistroAuditoria.objects.filter(evento='Correo verificado').exists())

    def test_public_account_creation_is_disabled(self):
        response = self.client.get('/login/registro/')
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response['Location'].startswith('/login/'))

        response = self.client.post('/login/registro/', {
            'username': 'cuenta_no_autorizada',
            'email': 'no-autorizada@example.org',
            'password1': 'SGR@2026Seguridad',
            'password2': 'SGR@2026Seguridad',
        })
        self.assertEqual(response.status_code, 302)
        self.assertFalse(User.objects.filter(username='cuenta_no_autorizada').exists())

    def test_authenticated_non_admin_cannot_create_accounts(self):
        self.client.force_login(self.user)
        response = self.client.get('/login/registro/')
        self.assertEqual(response.status_code, 403)

    def test_login_page_has_no_public_registration_link(self):
        response = self.client.get('/login/')
        self.assertNotContains(response, '/login/registro/')

    def test_invalid_and_expired_otp(self):
        self.profile.correo_verificado = False
        self.profile.save(update_fields=['correo_verificado'])
        emitir_codigo(self.user, SecurityProfile.PURPOSE_VERIFY)
        session = self.client.session
        session['pending_email'] = self.user.email
        session.save()

        self.client.post('/login/verificar-correo/', {'code': '000000'})
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.intentos_verificacion, 1)
        self.assertTrue(RegistroAuditoria.objects.filter(evento='OTP incorrecto').exists())

        self.profile.fecha_codigo = timezone.now() - timedelta(minutes=16)
        self.profile.save(update_fields=['fecha_codigo'])
        response = self.client.post('/login/verificar-correo/', {'code': self.get_code()})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'vigencia de 15 minutos')

    def test_otp_locks_after_five_attempts_and_resend_does_not_unlock(self):
        self.profile.correo_verificado = False
        self.profile.save(update_fields=['correo_verificado'])
        emitir_codigo(self.user, SecurityProfile.PURPOSE_VERIFY)
        session = self.client.session
        session['pending_email'] = self.user.email
        session.save()

        for _ in range(5):
            self.client.post('/login/verificar-correo/', {'code': '000000'})

        self.profile.refresh_from_db()
        self.assertEqual(self.profile.intentos_verificacion, 5)
        self.assertGreater(self.profile.bloqueado_hasta, timezone.now())
        self.client.post('/login/reenviar-verificacion/')
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.intentos_verificacion, 5)
        self.assertGreater(self.profile.bloqueado_hasta, timezone.now())

    def test_verification_code_resend_invalidates_previous_code(self):
        self.profile.correo_verificado = False
        self.profile.save(update_fields=['correo_verificado'])
        emitir_codigo(self.user, SecurityProfile.PURPOSE_VERIFY)
        first_code = self.get_code()
        self.profile.ultimo_envio_codigo = timezone.now() - timedelta(minutes=2)
        self.profile.save(update_fields=['ultimo_envio_codigo'])
        session = self.client.session
        session['pending_email'] = self.user.email
        session.save()

        self.client.post('/login/reenviar-verificacion/')

        second_code = self.get_code()
        self.assertNotEqual(first_code, second_code)
        self.profile.refresh_from_db()
        self.assertFalse(check_password(first_code, self.profile.codigo_verificacion))

    def test_password_recovery_requires_otp_and_updates_password(self):
        response = self.client.post('/login/recuperar/', {'email': 'missing@example.org'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/login/recuperar/codigo/')
        self.assertEqual(len(mail.outbox), 0)

        response = self.client.post('/login/recuperar/', {'email': self.user.email})
        self.assertRedirects(response, '/login/recuperar/codigo/')
        self.assertEqual(len(mail.outbox), 1)
        self.assertNotIn('sgr://password-reset', mail.outbox[0].body)
        code = self.get_code()

        response = self.client.post('/login/recuperar/codigo/', {'code': '000000'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Código inválido')

        response = self.client.post('/login/recuperar/codigo/', {'code': code})
        self.assertEqual(response.status_code, 302)
        link = response['Location']
        self.assertTrue(link.startswith('/login/recuperar/'))

        self.assertEqual(self.client.get(link).status_code, 200)
        response = self.client.post(link, {
            'new_password1': 'Nueva@Clave2026',
            'new_password2': 'Nueva@Clave2026',
        })

        self.assertRedirects(response, '/login/')
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Nueva@Clave2026'))
        self.assertTrue(RegistroAuditoria.objects.filter(evento='Contraseña recuperada').exists())

    def test_android_recovery_api_sends_deep_link_and_web_fallback(self):
        response = self.client.post(
            '/api/password-reset/request/',
            data=json.dumps({'email': self.user.email}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['ok'], True)
        self.assertEqual(len(mail.outbox), 1)
        message_body = mail.outbox[0].body
        deep_link_match = re.search(r'sgr://password-reset\?([^\s]+)', message_body)
        self.assertIsNotNone(deep_link_match)
        deep_link = f'sgr://password-reset?{deep_link_match.group(1)}'
        query = parse_qs(urlparse(deep_link).query)
        web_link = self.get_reset_link()
        bridge_match = re.search(r'http://testserver/api/password-reset/open/\?[^\s]+', message_body)
        self.assertIsNotNone(bridge_match)
        bridge_response = self.client.get(bridge_match.group(0))
        self.assertEqual(bridge_response.status_code, 200)
        self.assertContains(bridge_response, 'sgr://password-reset?')
        self.assertContains(bridge_response, 'intent://password-reset?')
        self.assertContains(bridge_response, 'package=com.example.proyectointegradomuni')

        self.assertIn('uid', query)
        self.assertIn('token', query)
        self.assertIn(web_link, message_body)
        web_path_parts = urlparse(web_link).path.strip('/').split('/')
        self.assertEqual(query['uid'][0], web_path_parts[-2])
        self.assertEqual(query['token'][0], web_path_parts[-1])

        response = self.client.post(
            '/api/password-reset/confirm/',
            data=json.dumps({
                'uid': query['uid'][0],
                'token': query['token'][0],
                'new_password1': 'Nueva@Clave2026',
                'new_password2': 'Nueva@Clave2026',
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['ok'], True)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)
        self.assertTrue(self.user.check_password('Nueva@Clave2026'))

    def test_android_recovery_api_verifies_otp_and_returns_token(self):
        self.client.post(
            '/api/password-reset/request/',
            data=json.dumps({'email': self.user.email}),
            content_type='application/json',
        )
        code = self.get_code()

        response = self.client.post(
            '/api/password-reset/verify/',
            data=json.dumps({'email': self.user.email, 'code': '000000'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['error'], 'invalid')

        response = self.client.post(
            '/api/password-reset/verify/',
            data=json.dumps({'email': self.user.email, 'code': code}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload['ok'])
        self.assertIn('uid', payload)
        self.assertIn('token', payload)

        response = self.client.post(
            '/api/password-reset/confirm/',
            data=json.dumps({
                'uid': payload['uid'],
                'token': payload['token'],
                'new_password1': 'Nueva@Clave2026',
                'new_password2': 'Nueva@Clave2026',
            }),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Nueva@Clave2026'))

    def test_android_recovery_api_does_not_enumerate_unknown_email(self):
        response = self.client.post(
            '/api/password-reset/request/',
            data=json.dumps({'email': 'missing@example.org'}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['ok'], True)
        self.assertEqual(len(mail.outbox), 0)

    def test_recovery_deactivates_until_link_is_used(self):
        self.client.post('/login/recuperar/', {'email': self.user.email})
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)
        self.assertTrue(self.user.security_profile.recuperacion_en_curso)

        link = self.get_reset_link()
        self.client.post(link, {
            'new_password1': 'Nueva@Clave2026',
            'new_password2': 'Nueva@Clave2026',
        })
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)
        self.assertFalse(self.user.security_profile.recuperacion_en_curso)

    def test_recovery_ip_rate_limit(self):
        from django.core.cache import cache
        from .security import permitir_solicitud_recuperacion

        cache.clear()
        request = RequestFactory().post('/login/recuperar/', REMOTE_ADDR='10.9.8.7')
        for _ in range(10):
            self.assertTrue(permitir_solicitud_recuperacion(request))
        self.assertFalse(permitir_solicitud_recuperacion(request))
        cache.clear()

    def test_recovery_link_is_single_use(self):
        self.client.post('/login/recuperar/', {'email': self.user.email})
        link = self.get_reset_link()
        self.client.post(link, {
            'new_password1': 'Nueva@Clave2026',
            'new_password2': 'Nueva@Clave2026',
        })

        response = self.client.get(link)
        self.assertRedirects(response, '/login/recuperar/')

    def test_recovery_requests_respect_resend_cooldown(self):
        self.client.post('/login/recuperar/', {'email': self.user.email})
        self.client.post('/login/recuperar/', {'email': self.user.email})
        self.assertEqual(len(mail.outbox), 1)

    def test_authenticated_password_change_requires_current_password_and_otp(self):
        self.client.force_login(self.user)
        response = self.client.post('/login/perfil/contrasena/', {'current_password': 'wrong'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

        response = self.client.post('/login/perfil/contrasena/', {'current_password': self.password})
        self.assertRedirects(response, '/login/perfil/contrasena/confirmar/')
        code = self.get_code()
        response = self.client.post('/login/perfil/contrasena/confirmar/', {
            'code': code,
            'new_password1': 'Nueva@Clave2026',
            'new_password2': 'Nueva@Clave2026',
        })

        self.assertRedirects(response, '/login/perfil/')
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Nueva@Clave2026'))
        self.assertTrue(RegistroAuditoria.objects.filter(evento='Contraseña cambiada').exists())

    def test_login_blocks_after_five_failed_attempts(self):
        for _ in range(5):
            self.client.post('/login/', {'username': 'no_existe', 'password': 'incorrecta'})
        self.assertTrue(login_bloqueado('no_existe', '127.0.0.1'))
        attempt = LoginAttempt.objects.filter(intentos=5).first()
        self.assertIsNotNone(attempt)
        self.assertEqual(attempt.intentos, 5)
        failed_audit = RegistroAuditoria.objects.filter(evento='Login fallido').first()
        self.assertEqual(failed_audit.usuario, 'no_existe')
        self.assertEqual(failed_audit.ip, '127.0.0.1')
        self.client.post('/login/', {'username': 'no_existe', 'password': 'incorrecta'})
        attempt.refresh_from_db()
        self.assertEqual(attempt.intentos, 5)

    def test_django_admin_no_es_publico(self):
        self.assertEqual(self.client.get('/admin/login/').status_code, 404)

    def test_logout_is_post_only_and_audited(self):
        self.client.force_login(self.user)
        response = self.client.post('/login/logout/')
        self.assertRedirects(response, '/login/')
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertTrue(RegistroAuditoria.objects.filter(evento='Logout').exists())

    def test_delete_endpoints_reject_get_requests(self):
        self.user.is_superuser = True
        self.user.save(update_fields=['is_superuser'])
        self.client.force_login(self.user)
        paths = (
            '/agenda/kanban/eliminar/1/',
            '/social/casos/1/eliminar/',
            '/metas/eliminar/1/',
        )
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 405)

    def test_role_permissions_are_enforced_on_direct_url(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get('/metas/').status_code, 403)

        view_permission = permiso.objects.get(codigo='metas.view')
        role = rol.objects.create(nombre='Planificador', descripcion='Gestiona metas')
        role.permisos.add(view_permission)
        UserRole.objects.create(user=self.user, rol=role)

        self.assertTrue(user_has_role_permission(self.user, 'metas.view'))
        response = self.client.get('/metas/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Configurar metas')
        self.assertNotContains(response, 'Tubo Kanban')

    def test_anonymous_recovery_page_hides_application_navigation(self):
        response = self.client.get('/login/recuperar/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Recuperar contraseña')
        self.assertNotContains(response, 'Fichas de Desempeño')
        self.assertNotContains(response, 'Atención Social (Casos)')
        self.assertNotContains(response, 'Configurar metas')
        self.assertNotContains(response, 'href="/agenda/kanban/"')

    def test_assigned_view_role_opens_protected_modules(self):
        permission_codes = [
            f'{resource}.view'
            for resource in (
                'delegaciones', 'desempeno', 'agenda', 'social', 'evidencias',
                'metas', 'auditoria', 'resumen', 'usuarios', 'roles',
            )
        ]
        role = rol.objects.create(
            nombre='Consulta general',
            descripcion='Acceso de lectura',
            consultar_auditoria=True,
        )
        role.permisos.add(*permiso.objects.filter(codigo__in=permission_codes))
        UserRole.objects.create(user=self.user, rol=role)
        self.client.force_login(self.user)

        routes = (
            '/', '/delegaciones/', '/desempeno/personal/', '/agenda/kanban/', '/social/casos/',
            '/evidencias/', '/metas/', '/auditoria/', '/resumen-alcalde/',
            '/usuarios/', '/roles/',
        )
        home_response = None
        delegaciones_response = None
        for route in routes:
            with self.subTest(route=route):
                response = self.client.get(route)
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, '>Buscar</button>')
                if route == '/':
                    home_response = response
                elif route == '/delegaciones/':
                    delegaciones_response = response
        self.assertContains(home_response, 'href="/resumen-alcalde/"')
        self.assertContains(home_response, 'href="/delegaciones/"')
        self.assertContains(delegaciones_response, 'data-delegaciones-input')

    def test_audit_stores_actor_and_ip(self):
        record = RegistroAuditoria.objects.create(
            fecha=timezone.localdate(),
            hora=timezone.localtime().time().replace(tzinfo=None),
            usuario='test',
            evento='Prueba',
            identificador='SEC-TEST-IP',
            ip='192.0.2.10',
        )
        self.assertEqual(record.ip, '192.0.2.10')

    def test_crud_changes_are_audited_from_request_context(self):
        delegation = Delegacion.objects.create(
            nombre='Delegación de prueba',
            encargado='Encargado de prueba',
            direccion='Calle de prueba 100',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.profile.delegacion = delegation
        self.profile.save(update_fields=['delegacion'])
        role = rol.objects.create(nombre='Agenda', descripcion='Puede crear compromisos')
        role.permisos.add(permiso.objects.get(codigo='agenda.create'))
        UserRole.objects.create(user=self.user, rol=role)
        self.client.force_login(self.user)

        response = self.client.post('/agenda/kanban/crear/', {
            'vecino': 'Juan Pérez',
            'telefono': '+56912345678',
            'territorio': delegation.pk,
            'descripcion': 'Reparar luminaria en espacio público.',
            'fecha_compromiso': (timezone.localdate() + timedelta(days=5)).isoformat(),
            'responsable': self.user.pk,
        })

        self.assertEqual(response.status_code, 302)
        commitment = Compromiso.objects.get()
        audit = RegistroAuditoria.objects.get(evento__startswith='Creación Compromiso vecinal')
        self.assertIn(str(commitment.pk), audit.evento)
        self.assertEqual(audit.usuario, self.user.username)
        self.assertEqual(audit.ip, '127.0.0.1')

    def test_compromiso_editar_inexistente_da_404(self):
        self.client.force_login(self.user)
        response = self.client.get('/agenda/kanban/editar/999999/')
        self.assertIn(response.status_code, (403, 404))

    def test_compromiso_exige_fecha_minima_3_dias(self):
        delegation = Delegacion.objects.create(
            nombre='Delegación fecha', encargado='Encargado', direccion='Calle 1',
        )
        self.profile.delegacion = delegation
        self.profile.save(update_fields=['delegacion'])
        role = rol.objects.create(nombre='Agenda fecha', descripcion='Crea compromisos')
        role.permisos.add(permiso.objects.get(codigo='agenda.create'))
        UserRole.objects.create(user=self.user, rol=role)
        self.client.force_login(self.user)

        manana = (timezone.localdate() + timedelta(days=1)).isoformat()
        self.client.post('/agenda/kanban/crear/', {
            'vecino': 'Juan Pérez',
            'telefono': '+56912345678',
            'territorio': delegation.pk,
            'descripcion': 'Reparar luminaria en espacio público.',
            'fecha_compromiso': manana,
            'responsable': self.user.pk,
        })
        self.assertEqual(Compromiso.objects.count(), 0)

    def test_registro_legacy_redirige_al_modulo_actividades(self):
        delegation = Delegacion.objects.create(
            nombre='Delegacion desempeno', encargado='Encargado', direccion='Calle 1',
        )
        self.profile.delegacion = delegation
        self.profile.save(update_fields=['delegacion'])
        funcionario = Funcionario.objects.create(
            nombre='Funcionario Desempeno', cargo='Profesional', delegacion=delegation,
        )
        funcionario.items.create(nombre='Reuniones', meta=40, avance=0)

        role = rol.objects.create(nombre='Desempeno', descripcion='Edita desempeno')
        role.permisos.add(
            permiso.objects.get(codigo='desempeno.edit'),
            permiso.objects.get(codigo='actividades.create'),
        )
        UserRole.objects.create(user=self.user, rol=role)
        self.client.force_login(self.user)

        response = self.client.post(f'/desempeno/personal/{funcionario.pk}/registrar/', {
            'cantidad': '5',
            'tipo_item': '1',
        })

        self.assertEqual(response.status_code, 302)
        self.assertIn('/actividades-app/', response['Location'])
        self.assertEqual(Compromiso.objects.count(), 0)

    def test_compromiso_cambia_de_etapa_y_registra_historial(self):
        delegation = Delegacion.objects.create(
            nombre='Delegación etapas', encargado='Encargado', direccion='Calle 1',
        )
        self.profile.delegacion = delegation
        self.profile.save(update_fields=['delegacion'])
        role = rol.objects.create(nombre='Agenda etapas', descripcion='Edita agenda')
        role.permisos.add(*permiso.objects.filter(codigo__in=['agenda.edit', 'agenda.manage_own']))
        UserRole.objects.create(user=self.user, rol=role)
        Funcionario.objects.create(
            nombre='Funcionario etapas', cargo='Profesional',
            delegacion=delegation, cuenta=self.user,
        )
        self.client.force_login(self.user)

        compromiso = Compromiso.objects.create(
            vecino='Vecino etapas', telefono='+56912345678', territorio=delegation,
            descripcion='Requerimiento de prueba', estado=Compromiso.ESTADO_EN_PROCESO,
            fecha_compromiso=timezone.localdate(), responsable=self.user,
        )

        # El kanban permite mover entre etapas de trabajo y registra el historial.
        self.client.post(f'/agenda/kanban/estado/{compromiso.pk}/', {'estado': Compromiso.ESTADO_INGRESADO})
        compromiso.refresh_from_db()
        self.assertEqual(compromiso.estado, Compromiso.ESTADO_INGRESADO)

        self.client.post(f'/agenda/kanban/estado/{compromiso.pk}/', {'estado': Compromiso.ESTADO_PENDIENTE})
        compromiso.refresh_from_db()
        self.assertEqual(compromiso.estado, Compromiso.ESTADO_PENDIENTE)

        self.client.post(f'/agenda/kanban/estado/{compromiso.pk}/', {'estado': Compromiso.ESTADO_EN_PROCESO})
        compromiso.refresh_from_db()
        self.assertEqual(compromiso.estado, Compromiso.ESTADO_EN_PROCESO)
        self.assertEqual(compromiso.avances.count(), 3)

        # Un estado inválido no cambia nada.
        self.client.post(f'/agenda/kanban/estado/{compromiso.pk}/', {'estado': 'Invalido'})
        compromiso.refresh_from_db()
        self.assertEqual(compromiso.estado, Compromiso.ESTADO_EN_PROCESO)

    def test_sweetalert_is_loaded_by_central_templates(self):
        response = self.client.get('/login/')
        self.assertContains(response, 'sweetalert2.all.min.js')
        self.assertContains(response, 'sgr-alerts.js')
        self.assertContains(response, 'css/sgr-theme.css')
        self.assertContains(response, 'img/muni-logo-blanco.png')
        self.assertNotContains(response, 'cdn.jsdelivr.net')

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.console.EmailBackend')
    def test_development_console_email_backend_needs_no_smtp(self):
        output = StringIO()
        with redirect_stdout(output):
            sent_count = send_mail(
                'Prueba OTP', 'Código 123456', None, ['desarrollo@example.invalid'],
            )
        self.assertEqual(sent_count, 1)
        self.assertIn('Código 123456', output.getvalue())

    @override_settings(
        SECURE_HSTS_SECONDS=300,
        SECURE_HSTS_INCLUDE_SUBDOMAINS=True,
        SECURE_HSTS_PRELOAD=True,
    )
    def test_https_hsts_can_be_enabled_without_rewriting_views(self):
        self.client.force_login(self.user)

        response = self.client.get('/login/perfil/', secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response['Strict-Transport-Security'],
            'max-age=300; includeSubDomains; preload',
        )

    def test_password_policy_rejects_weak_passwords(self):
        for password in ('123456', 'password', 'admin123', 'qwerty', 'sinmayuscula2026!'):
            with self.subTest(password=password):
                with self.assertRaises(ValidationError):
                    validate_password(password, self.user)
        validate_password('SGR@2026Seguridad', self.user)

    def test_login_blocks_per_account_across_ips(self):
        for ip in ('10.0.0.1', '10.0.0.2', '10.0.0.3', '10.0.0.4', '10.0.0.5'):
            self.client.post(
                '/login/',
                {'username': self.user.username, 'password': 'incorrecta'},
                REMOTE_ADDR=ip,
            )
        self.assertTrue(login_bloqueado(self.user.username, '10.0.0.6'))

    def test_login_blocks_per_ip_across_accounts(self):
        for name in ('cuenta_a', 'cuenta_b', 'cuenta_c', 'cuenta_d', 'cuenta_e'):
            self.client.post(
                '/login/',
                {'username': name, 'password': 'incorrecta'},
                REMOTE_ADDR='10.0.0.9',
            )
        self.assertTrue(login_bloqueado('otra_cuenta', '10.0.0.9'))

    def test_otp_lockout_preserved_on_resend(self):
        profile = self.user.security_profile
        profile.intentos_verificacion = 3
        profile.tipo_codigo = SecurityProfile.PURPOSE_VERIFY
        profile.fecha_codigo = timezone.now() - timedelta(seconds=30)
        profile.ultimo_envio_codigo = timezone.now() - timedelta(seconds=120)
        profile.save(update_fields=['intentos_verificacion', 'tipo_codigo', 'fecha_codigo', 'ultimo_envio_codigo'])
        self.assertTrue(emitir_codigo(self.user, SecurityProfile.PURPOSE_VERIFY))
        profile.refresh_from_db()
        self.assertEqual(profile.intentos_verificacion, 3)

    def test_recovery_rate_limited_three_per_hour(self):
        profile = self.user.security_profile
        for _ in range(3):
            profile.ultimo_envio_codigo = timezone.now() - timedelta(seconds=120)
            profile.save(update_fields=['ultimo_envio_codigo'])
            self.assertTrue(emitir_codigo(self.user, SecurityProfile.PURPOSE_RESET))
        profile.ultimo_envio_codigo = timezone.now() - timedelta(seconds=120)
        profile.save(update_fields=['ultimo_envio_codigo'])
        self.assertFalse(emitir_codigo(self.user, SecurityProfile.PURPOSE_RESET))

    def test_registro_requires_role_permission(self):
        self.user.is_staff = True
        self.user.save(update_fields=['is_staff'])
        self.client.force_login(self.user)
        self.assertEqual(self.client.get('/login/registro/').status_code, 403)

    def test_inactive_user_is_treated_as_anonymous(self):
        self.client.force_login(self.user)
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])
        response = self.client.get('/login/perfil/')
        # Django invalida la sesión de un usuario inactivo y lo manda al login.
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response['Location'])

    def test_security_headers_present(self):
        response = self.client.get('/login/')
        self.assertEqual(response['X-Frame-Options'], 'DENY')
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
        self.assertIn("default-src 'self'", response['Content-Security-Policy'])
        self.assertIn('geolocation=()', response['Permissions-Policy'])


class RutPrefixHashTests(TestCase):
    def test_prefijos_normalizan_formato_y_depende_de_la_clave(self):
        from sgr_project.crypto import huellas_prefijos_rut_con_clave

        con_formato = huellas_prefijos_rut_con_clave('12.345.678-5', 'clave-a')
        sin_formato = huellas_prefijos_rut_con_clave('123456785', 'clave-a')
        otra_clave = huellas_prefijos_rut_con_clave('123456785', 'clave-b')

        self.assertEqual(con_formato, sin_formato)
        self.assertEqual([longitud for longitud, _ in con_formato], list(range(3, 10)))
        self.assertNotEqual(con_formato, otra_clave)
        self.assertTrue(all(len(hash_prefijo) == 64 for _, hash_prefijo in con_formato))

    def test_vecino_encrypts_sensitive_fields(self):
        from django.db import connection

        from vecinosApp.models import Vecino

        delegation = Delegacion.objects.create(
            nombre='Delegación cifrado',
            encargado='Encargado',
            direccion='Calle 123',
            tipo='Urbana',
        )
        vecino = Vecino.objects.create(
            nombre='Vecino cifrado',
            rut='12.345.678-5',
            direccion='Dirección privada',
            telefono='+56912345678',
            territorio=delegation,
        )
        with connection.cursor() as cursor:
            cursor.execute(
                'SELECT rut, direccion, telefono FROM vecinosApp_vecino WHERE id = %s',
                [vecino.pk],
            )
            raw = cursor.fetchone()
        self.assertEqual(len(raw), 3)
        for valor in raw:
            self.assertTrue(valor.startswith('v1:'))

    def test_validators_reject_special_chars(self):
        from sgr_project.validators import validar_direccion, validar_nombre, validar_sin_caracteres_especiales

        for nombre_invalido in ('!%#&$', 'Juan 123', 'María @#$'):
            with self.subTest(nombre=nombre_invalido):
                with self.assertRaises(ValidationError):
                    validar_nombre(nombre_invalido)

        for direccion_invalida in ('#&$/', 'Calle #100'):
            with self.subTest(direccion=direccion_invalida):
                with self.assertRaises(ValidationError):
                    validar_direccion(direccion_invalida)

        with self.assertRaises(ValidationError):
            validar_sin_caracteres_especiales('Titulo @#$')

        # Valores válidos no deben lanzar error
        validar_nombre('Juan Pérez')
        validar_direccion("Av. 18 S/N O'Higgins")
        validar_sin_caracteres_especiales('Feria 2026')


class OtpLoginSeparationTests(TestCase):
    """El código de verificación (OTP) tiene su propio contador y NO descuenta
    los intentos de inicio de sesión (LoginAttempt)."""

    password = 'Municipal@2026Segura'

    def setUp(self):
        self.user = User.objects.create_user(
            username='usuario_otp',
            email='otp@example.org',
            password=self.password,
        )
        self.profile = self.user.security_profile
        self.profile.correo_verificado = True
        self.profile.save(update_fields=['correo_verificado'])

    def test_codigo_incorrecto_no_descuenta_intentos_de_login(self):
        emitir_codigo(self.user, SecurityProfile.PURPOSE_VERIFY)
        session = self.client.session
        session['pending_email'] = self.user.email
        session.save()

        # Cinco códigos incorrectos agotan el contador OTP, no el de login.
        for _ in range(5):
            self.client.post('/login/verificar-correo/', {'code': '000000'})

        self.profile.refresh_from_db()
        self.assertEqual(self.profile.intentos_verificacion, 5)
        self.assertEqual(LoginAttempt.objects.count(), 0)
        self.assertFalse(login_bloqueado(self.user.username, '127.0.0.1'))

        # Y la cuenta sigue pudiendo iniciar sesión con su contraseña correcta.
        response = self.client.post('/login/', {
            'username': self.user.username,
            'password': self.password,
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/login/perfil/')


class InputValidationTests(TestCase):
    password = 'Municipal@2026Segura'

    def setUp(self):
        self.user = User.objects.create_user(
            username='usuario_validacion',
            email='validacion@example.org',
            password=self.password,
        )

    def test_correos_con_caracteres_invalidos_son_rechazados(self):
        from sgr_project.validators import validar_correo

        invalidos = [
            'sin arroba',
            'hola@',
            '@dominio.cl',
            'hola@@dominio.cl',
            'hola dominio.cl',
            'hola@dominio',
            'hola@dominio.c',
            'hola@dom inio.cl',
            'hola@dominio.cl/sql',
            'hola@dominio.cl;drop',
            'hola(comentario)@dominio.cl',
            'hola"quote"@dominio.cl',
            'hola@dominio.cl\x00',
        ]
        for correo in invalidos:
            with self.subTest(correo=correo):
                with self.assertRaises(ValidationError):
                    validar_correo(correo)

        validos = [
            'nombre.apellido@dominio.cl',
            'nombre+tag@dominio.cl',
            'nombre@sub.dominio.cl',
        ]
        for correo in validos:
            with self.subTest(correo=correo):
                validar_correo(correo)

    def test_cuenta_form_rechaza_email_invalido(self):
        from gestion_institucional.models import Delegacion
        from rolCRUDApp.models import rol
        from usuariosCRUDApp.forms import CuentaForm

        rol_obj = rol.objects.create(nombre='Operador validación', descripcion='Prueba')
        delegacion = Delegacion.objects.create(
            nombre='Delegación validación', encargado='Juan Pérez',
            direccion='Av. Validación 1', tipo=Delegacion.TIPO_URBANA,
        )
        for email in ('hola', 'hola@', 'hola@dominio', 'hola dominio.cl'):
            with self.subTest(email=email):
                form = CuentaForm(data={
                    'email': email,
                    'first_name': 'Juan',
                    'last_name': 'Pérez',
                    'roles': rol_obj.pk,
                    'delegacion': delegacion.pk,
                })
                self.assertFalse(form.is_valid())
                self.assertIn('email', form.errors)

        form = CuentaForm(data={
            'email': 'juan@dominio.cl',
            'first_name': 'Juan',
            'last_name': 'Pérez',
            'roles': rol_obj.pk,
            'delegacion': delegacion.pk,
            'password': self.password,
            'confirmar': self.password,
        })
        self.assertTrue(form.is_valid(), form.errors)

    def test_nombres_con_caracteres_invalidos_son_rechazados(self):
        from sgr_project.validators import validar_nombre

        invalidos = [
            'Juan 123',
            'María @#$',
            '!%#&$',
            'Juan<script>',
            'Juan.Pérez',
            "Juan O'Higgins",
            'asdf qwer',
            'qqqq',
            'bcdfghjkl',
            'Juan--Perez',
        ]
        for nombre in invalidos:
            with self.subTest(nombre=nombre):
                with self.assertRaises(ValidationError):
                    validar_nombre(nombre)

        for nombre in ('Juan Pérez', 'María José', 'Ñandú'):
            with self.subTest(nombre=nombre):
                validar_nombre(nombre)

    def test_fecha_compromiso_rechaza_fechas_invalidas_o_muy_cercanas(self):
        from agenda_colectiva.forms import CompromisoForm
        from gestion_institucional.models import Delegacion

        delegacion = Delegacion.objects.create(
            nombre='Delegación fechas', encargado='Encargado', direccion='Calle 1',
        )
        responsable = User.objects.create_user(
            username='respfechas', email='respfechas@example.org',
            password='Municipal@2026Segura', first_name='Rosa', last_name='Fechas',
        )
        hoy = timezone.localdate()

        def form_data(fecha):
            return {
                'vecino': 'Juan Pérez',
                'telefono': '+56912345678',
                'territorio': delegacion.pk,
                'descripcion': 'Reparar luminaria en espacio público.',
                'fecha_compromiso': fecha,
                'responsable': responsable.pk,
            }

        form = CompromisoForm(data=form_data('31/02/2026'))
        self.assertFalse(form.is_valid())
        self.assertIn('fecha_compromiso', form.errors)

        for dias in (0, 1, 2):
            with self.subTest(dias=dias):
                form = CompromisoForm(data=form_data((hoy + timedelta(days=dias)).isoformat()))
                self.assertFalse(form.is_valid())
                self.assertIn('fecha_compromiso', form.errors)

        form = CompromisoForm(data=form_data((hoy + timedelta(days=3)).isoformat()))
        self.assertTrue(form.is_valid(), form.errors)


class PeriodoMedicionCabeceraTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='periodo_cabecera', email='periodo-cabecera@example.org',
            password='Municipal@2026Segura',
        )
        self.delegacion_a = Delegacion.objects.create(
            nombre='Delegación Cabecera A', encargado='Encargado A', direccion='Calle Cabecera A',
        )
        self.delegacion_b = Delegacion.objects.create(
            nombre='Delegación Cabecera B', encargado='Encargado B', direccion='Calle Cabecera B',
        )
        self.user.security_profile.correo_verificado = True
        self.user.security_profile.delegacion = self.delegacion_a
        self.user.security_profile.save(update_fields=['correo_verificado', 'delegacion'])
        self.user.security_profile.delegaciones_autorizadas.set([
            self.delegacion_a, self.delegacion_b,
        ])
        self.request = RequestFactory().get('/')
        self.request.user = self.user
        self.request.session = {'delegacion_activa_id': self.delegacion_b.pk}

    def test_contexto_usa_el_periodo_de_la_delegacion_activa(self):
        periodo = Periodo.objects.create(
            nombre='Trimestre delegación B',
            estado=Periodo.ESTADO_ACTIVO,
            fecha_inicio=timezone.localdate(),
            fecha_fin=timezone.localdate() + timedelta(days=12),
        )
        periodo.delegaciones.add(self.delegacion_b)

        contexto = contexto_delegacion(self.request)

        self.assertEqual(contexto['periodo_medicion_actual'], periodo)
        self.assertEqual(contexto['periodo_medicion_actual'].dias_restantes, 12)

    def test_contexto_no_presenta_periodos_inactivos_como_actuales(self):
        periodo = Periodo.objects.create(
            nombre='Período inactivo', estado=Periodo.ESTADO_INACTIVO,
        )
        periodo.delegaciones.add(self.delegacion_b)

        contexto = contexto_delegacion(self.request)

        self.assertIsNone(contexto['periodo_medicion_actual'])


class CumplimientoTests(TestCase):
    password = 'Municipal@2026Segura'

    def setUp(self):
        self.user = User.objects.create_superuser(
            username='auditor', email='auditor@example.org', password=self.password,
        )
        self.user.security_profile.correo_verificado = True
        self.user.security_profile.save(update_fields=['correo_verificado'])

    def test_login_acepta_correo_o_usuario(self):
        for identificador in (self.user.username, self.user.email):
            with self.subTest(identificador=identificador):
                self.client.logout()
                response = self.client.post('/login/', {
                    'username': identificador,
                    'password': self.password,
                })
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response['Location'], '/login/perfil/')

    def test_cambio_delegacion_actualiza_contexto(self):
        d1 = Delegacion.objects.create(nombre='Delegación A', encargado='e', direccion='c1')
        d2 = Delegacion.objects.create(nombre='Delegación B', encargado='e', direccion='c2')
        self.client.force_login(self.user)
        response = self.client.post('/login/cambiar-delegacion/', {
            'delegacion_id': d2.pk,
            'next': '/login/perfil/',
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.session['delegacion_activa_id'], d2.pk)

    def test_administrador_cambia_contexto_sin_perder_vision_global_del_tubo(self):
        from agenda_colectiva.views import _form_compromiso_social
        from loginApp.security import delegacion_filtro

        centro = Delegacion.objects.create(nombre='Centro', direccion='Calle Centro 1')
        norte = Delegacion.objects.create(nombre='Norte', direccion='Calle Norte 2')
        admin = User.objects.create_user(username='admin_territorial')
        perfil = admin.security_profile
        perfil.correo_verificado = True
        perfil.delegacion = centro
        perfil.save(update_fields=['correo_verificado', 'delegacion'])
        perfil.delegaciones_autorizadas.add(centro)
        administrador = rol.objects.create(nombre='Administrador', tipo_rol='admin')
        administrador.permisos.add(permiso.objects.get(codigo='acceso.vision_global'))
        UserRole.objects.create(user=admin, rol=administrador)
        self.client.force_login(admin)
        perfil_url = reverse('perfil')
        self.assertContains(self.client.get(perfil_url), 'modal-delegacion-sesion')
        self.assertRedirects(self.client.post(reverse('cambiar_delegacion'), {
            'delegacion_id': norte.pk, 'next': perfil_url,
        }), perfil_url)
        self.assertEqual(self.client.session['delegacion_activa_id'], norte.pk)

        request = RequestFactory().get('/')
        request.user = admin
        request.session = self.client.session
        self.assertIsNone(delegacion_filtro(request))
        self.assertEqual(_form_compromiso_social(request, None).initial['territorio'], norte.pk)
        perfil.refresh_from_db()
        self.assertEqual(perfil.delegacion, centro)

    def test_switch_de_alcance_conserva_la_preferencia_entre_listados(self):
        centro = Delegacion.objects.create(nombre='Centro para alcance', direccion='Calle Centro 1')
        norte = Delegacion.objects.create(nombre='Norte para alcance', direccion='Calle Norte 2')
        perfil = self.user.security_profile
        perfil.delegacion = centro
        perfil.save(update_fields=['delegacion'])
        for territorio, nombre in ((centro, 'Compromiso Centro'), (norte, 'Compromiso Norte')):
            Compromiso.objects.create(
                territorio=territorio, vecino=nombre, descripcion='Compromiso para prueba',
                fecha_compromiso=timezone.localdate() + timedelta(days=5),
            )
            Funcionario.objects.create(delegacion=territorio, nombre=nombre)
        self.client.force_login(self.user)
        tablero = reverse('tubo_tablero')
        fichas = reverse('ficha_personal_lista')
        self.assertContains(self.client.get(tablero), 'Compromiso Norte')
        switch = reverse('cambiar_alcance_listados')
        self.assertRedirects(self.client.post(switch, {'next': tablero, 'local': '1'}), tablero)
        self.assertNotContains(self.client.get(tablero), 'Compromiso Norte')
        self.assertNotContains(self.client.get(fichas), 'Compromiso Norte')
        self.assertContains(self.client.get(fichas), 'Compromiso Centro')
        self.assertRedirects(self.client.post(switch, {'next': fichas}), fichas)
        self.assertContains(self.client.get(tablero), 'Compromiso Norte')

    def test_delegaciones_paginadas_con_total(self):
        for i in range(15):
            Delegacion.objects.create(nombre=f'Delegación {i}', encargado='e', direccion=f'c{i}')
        self.client.force_login(self.user)
        response = self.client.get('/delegaciones/')
        self.assertContains(response, 'Total de resultados: 15')
        self.assertContains(response, 'page=2')


class CambioObligatorioContrasenaTests(TestCase):
    password = 'Municipal@2026Segura'

    def setUp(self):
        mail.outbox.clear()
        self.user = User.objects.create_user(
            username='temporal_prueba', email='temporal@example.org', password=self.password,
        )
        self.profile = self.user.security_profile
        self.profile.correo_verificado = True
        self.profile.debe_cambiar_contrasena = True
        self.profile.save(update_fields=['correo_verificado', 'debe_cambiar_contrasena'])

    def _codigo(self):
        return re.search(r'\b(\d{6})\b', mail.outbox[-1].body).group(1)

    def test_cuenta_con_temporal_es_redirigida_a_cambiar_contrasena(self):
        self.client.force_login(self.user)
        response = self.client.get('/login/perfil/')
        self.assertRedirects(response, '/login/cambio-obligatorio/')

        response = self.client.get('/')
        self.assertRedirects(response, '/login/cambio-obligatorio/')

    def test_no_puede_cerrar_sesion_hasta_cambiar_la_contrasena(self):
        self.client.force_login(self.user)
        response = self.client.post('/login/logout/')
        self.assertRedirects(response, '/login/cambio-obligatorio/')
        self.assertIn('_auth_user_id', self.client.session)

    def test_cambio_obligatorio_por_codigo_sin_pedir_la_actual(self):
        self.client.force_login(self.user)
        response = self.client.get('/login/cambio-obligatorio/')
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            '/login/cambio-obligatorio/',
            {'accion': 'verificar', 'code': self._codigo()},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['ok'])

        response = self.client.post('/login/cambio-obligatorio/', {
            'accion': 'guardar',
            'new_password1': 'NuevaClave@2026Segura',
            'new_password2': 'NuevaClave@2026Segura',
        })
        self.assertRedirects(response, '/login/perfil/')
        self.profile.refresh_from_db()
        self.assertFalse(self.profile.debe_cambiar_contrasena)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NuevaClave@2026Segura'))
        self.assertIn('_auth_user_id', self.client.session)

    def test_tras_cambiar_la_contrasena_puede_cerrar_sesion(self):
        self.client.force_login(self.user)
        self.client.post('/login/perfil/contrasena/', {'current_password': self.password})
        self.client.post('/login/perfil/contrasena/confirmar/', {
            'new_password1': 'NuevaClave@2026Segura',
            'new_password2': 'NuevaClave@2026Segura',
            'code': self._codigo(),
        })
        response = self.client.post('/login/logout/')
        self.assertRedirects(response, '/login/')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_cambio_exitoso_limpia_la_marca_y_permite_navegar(self):
        self.client.force_login(self.user)

        response = self.client.post('/login/perfil/contrasena/', {'current_password': self.password})
        self.assertRedirects(response, '/login/perfil/contrasena/confirmar/')

        response = self.client.post('/login/perfil/contrasena/confirmar/', {
            'new_password1': 'NuevaClave@2026Segura',
            'new_password2': 'NuevaClave@2026Segura',
            'code': self._codigo(),
        })
        self.assertRedirects(response, '/login/perfil/')

        self.profile.refresh_from_db()
        self.assertFalse(self.profile.debe_cambiar_contrasena)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NuevaClave@2026Segura'))
        self.assertEqual(self.client.get('/login/perfil/').status_code, 200)


class FiltroModulosDelegacionTests(TestCase):
    def setUp(self):
        mail.outbox.clear()
        self.user = User.objects.create_user(
            username='delegado_modulos', email='delegado@example.org',
            password='Municipal@2026Segura',
        )
        self.profile = self.user.security_profile
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Módulos', encargado='Encargado Prueba',
            direccion='Calle 1', tipo=Delegacion.TIPO_URBANA, modulos=['agenda'],
        )
        self.profile.correo_verificado = True
        self.profile.delegacion = self.delegacion
        self.profile.save(update_fields=['correo_verificado', 'delegacion'])
        self.profile.delegaciones_autorizadas.set([self.delegacion])

        cargo = rol.objects.create(nombre='Cargo módulos', descripcion='Para test')
        cargo.permisos.add(permiso.objects.get(codigo='agenda.view'))
        cargo.permisos.add(permiso.objects.get(codigo='social.view'))
        UserRole.objects.create(user=self.user, rol=cargo)

    def test_sidebar_solo_muestra_modulos_de_la_delegacion(self):
        self.client.force_login(self.user)
        response = self.client.get('/login/perfil/')
        self.assertEqual(response.status_code, 200)
        self.assertIn('agenda', response.context['nav_modules'])
        self.assertNotIn('social', response.context['nav_modules'])

    def test_delegacion_sin_modulos_no_restringe(self):
        self.delegacion.modulos = []
        self.delegacion.save(update_fields=['modulos'])
        self.client.force_login(self.user)
        response = self.client.get('/login/perfil/')
        self.assertIn('agenda', response.context['nav_modules'])
        self.assertIn('social', response.context['nav_modules'])


class PasskeyTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='passkeyuser', email='passkey@example.org',
            password='Municipal@2026Segura',
        )
        self.perfil = self.user.security_profile
        self.perfil.correo_verificado = True
        self.perfil.save(update_fields=['correo_verificado'])
        self.client.force_login(self.user)

    @override_settings(PASSKEY_RP_ID='testserver', PASSKEY_ORIGIN='https://testserver')
    def test_opciones_de_registro_por_https(self):
        respuesta = self.client.post(reverse('passkey_registrar_opciones'), secure=True)

        self.assertEqual(respuesta.status_code, 200)
        datos = respuesta.json()
        self.assertEqual(datos['rp']['id'], 'testserver')
        self.assertIn('challenge', datos)
        self.assertIn('passkey_challenge', self.client.session)

    def test_registro_requiere_https(self):
        respuesta = self.client.post(reverse('passkey_registrar_opciones'))

        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(respuesta.json()['error'], 'https_required')

    @override_settings(PASSKEY_RP_ID='testserver', PASSKEY_ORIGIN='https://testserver')
    def test_opciones_de_login_anonimo_por_https(self):
        self.client.logout()

        respuesta = self.client.post(reverse('passkey_login_opciones'), secure=True)

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('challenge', respuesta.json())

    def test_perfil_lista_y_elimina_passkeys(self):
        passkey = PasskeyCredential.objects.create(
            user=self.user, credential_id='credencial-prueba',
            public_key='clave-publica', nombre='Notebook personal',
        )
        respuesta = self.client.get(reverse('perfil'))
        self.assertContains(respuesta, 'Notebook personal')

        respuesta = self.client.post(reverse('passkey_eliminar', args=[passkey.pk]))
        self.assertRedirects(respuesta, reverse('perfil'))
        self.assertFalse(PasskeyCredential.objects.filter(pk=passkey.pk).exists())


class TourBienvenidaTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='touruser', email='tour@example.org',
            password='Municipal@2026Segura',
        )
        self.perfil = self.user.security_profile
        self.perfil.correo_verificado = True
        self.perfil.save(update_fields=['correo_verificado'])
        self.client.force_login(self.user)

    def test_tour_aparece_en_el_primer_ingreso_y_se_marca_completado(self):
        respuesta = self.client.get(reverse('perfil'))
        self.assertContains(respuesta, 'data-tour-url')
        self.assertContains(respuesta, 'sgr-tour.js')

        respuesta = self.client.post(reverse('completar_tour'))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), {'ok': True})
        self.perfil.refresh_from_db()
        self.assertTrue(self.perfil.tour_completado)

        respuesta = self.client.get(reverse('perfil'))
        self.assertNotContains(respuesta, 'data-tour-url')
        self.assertNotContains(respuesta, 'sgr-tour.js')

    def test_reiniciar_tour_desde_perfil(self):
        self.perfil.tour_completado = True
        self.perfil.save(update_fields=['tour_completado'])

        respuesta = self.client.post(reverse('reiniciar_tour'))

        self.assertRedirects(respuesta, reverse('inicio'))
        self.perfil.refresh_from_db()
        self.assertFalse(self.perfil.tour_completado)
        self.assertContains(self.client.get(reverse('inicio')), 'data-tour-url')

    def test_completar_tour_requiere_autenticacion_y_post(self):
        self.client.logout()
        self.assertEqual(self.client.post(reverse('completar_tour')).status_code, 302)

        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('completar_tour')).status_code, 405)

    def test_login_anonimo_no_muestra_el_tour(self):
        self.client.logout()
        respuesta = self.client.get(reverse('login'))
        self.assertNotContains(respuesta, 'data-tour-url')
        self.assertNotContains(respuesta, 'sgr-tour.js')

class TwoFactorTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='dofauser', email='dofa@example.org',
            password='Municipal@2026Segura',
        )
        self.perfil = self.user.security_profile
        self.perfil.correo_verificado = True
        self.perfil.save(update_fields=['correo_verificado'])
        self.secret = pyotp.random_base32()

    def _activar(self, confirmado=True):
        self.perfil.two_factor_enabled = True
        self.perfil.totp_secret = self.secret
        self.perfil.totp_confirmado_en = timezone.now() if confirmado else None
        self.perfil.save(update_fields=[
            'two_factor_enabled', 'totp_secret', 'totp_confirmado_en',
        ])

    def test_activar_2fa_exige_contrasena_y_codigo(self):
        self.client.force_login(self.user)
        respuesta = self.client.post(reverse('2fa_configurar'), {
            'accion': 'generar', 'password': 'incorrecta',
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(self.perfil.two_factor_enabled)

        respuesta = self.client.post(reverse('2fa_configurar'), {
            'accion': 'generar', 'password': 'Municipal@2026Segura',
        })
        self.assertEqual(respuesta.status_code, 200)
        secreto = self.client.session['2fa_setup_secret']
        self.assertIn('data:image/png;base64,', respuesta.content.decode())

        respuesta = self.client.post(reverse('2fa_configurar'), {
            'accion': 'confirmar', 'codigo': '000000',
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(self.perfil.two_factor_enabled)

        respuesta = self.client.post(reverse('2fa_configurar'), {
            'accion': 'confirmar', 'codigo': pyotp.TOTP(secreto).now(),
        })
        self.assertRedirects(respuesta, reverse('perfil'))
        self.perfil.refresh_from_db()
        self.assertTrue(self.perfil.two_factor_enabled)
        self.assertEqual(self.perfil.totp_secret, secreto)

    def test_login_pide_totp_y_no_autentica_antes(self):
        self._activar()

        respuesta = self.client.post(reverse('login'), {
            'username': 'dofauser', 'password': 'Municipal@2026Segura',
        })

        self.assertRedirects(respuesta, reverse('2fa_verificar'))
        self.assertNotIn('_auth_user_id', self.client.session)

        respuesta = self.client.post(reverse('2fa_verificar'), {
            'codigo': pyotp.TOTP(self.secret).now(),
        })
        self.assertRedirects(respuesta, reverse('perfil'))
        self.assertIn('_auth_user_id', self.client.session)

    def test_login_permite_codigo_por_correo_como_respaldo(self):
        self._activar(confirmado=False)
        self.client.post(reverse('login'), {
            'username': 'dofauser', 'password': 'Municipal@2026Segura',
        })
        self.assertTrue(mail.outbox)
        codigo = re.search(r'\b(\d{6})\b', mail.outbox[-1].body).group(1)

        respuesta = self.client.post(reverse('2fa_verificar'), {'codigo': codigo})

        self.assertRedirects(respuesta, reverse('perfil'))
        self.assertIn('_auth_user_id', self.client.session)

    def test_desactivar_2fa_exige_contrasena(self):
        self._activar()
        self.client.force_login(self.user)

        respuesta = self.client.post(reverse('2fa_desactivar'), {'password': 'mala'})
        self.assertRedirects(respuesta, reverse('perfil'))
        self.perfil.refresh_from_db()
        self.assertTrue(self.perfil.two_factor_enabled)

        respuesta = self.client.post(
            reverse('2fa_desactivar'), {'password': 'Municipal@2026Segura'},
        )
        self.assertRedirects(respuesta, reverse('perfil'))
        self.perfil.refresh_from_db()
        self.assertFalse(self.perfil.two_factor_enabled)
        self.assertEqual(self.perfil.totp_secret, '')

    def test_verificacion_pendiente_expira(self):
        self._activar()
        self.client.post(reverse('login'), {
            'username': 'dofauser', 'password': 'Municipal@2026Segura',
        })
        sesion = self.client.session
        sesion['2fa_desde'] = sesion['2fa_desde'] - 700
        sesion.save()

        respuesta = self.client.get(reverse('2fa_verificar'))

        self.assertRedirects(respuesta, reverse('login'))

    def test_barra_lateral_permite_repetir_el_tour(self):
        self.client.force_login(self.user)
        respuesta = self.client.get(reverse('perfil'))
        self.assertContains(respuesta, 'Repetir tour de inicio')
