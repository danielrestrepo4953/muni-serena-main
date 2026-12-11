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


class AlcanceTuboMovilTests(TestCase):
    url = '/api/tubo/'

    def setUp(self):
        from django.contrib.auth import get_user_model
        from agenda_colectiva.models import Compromiso
        from gestion_institucional.models import Delegacion
        from rolCRUDApp.models import UserRole, rol
        from django.utils import timezone

        self.centro = Delegacion.objects.create(nombre='Centro')
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.inactiva = Delegacion.objects.create(nombre='Inactiva', activo=False)
        self.usuario = get_user_model().objects.create_user(username='lector-terreno')
        perfil = self.usuario.security_profile
        perfil.delegacion = self.centro
        perfil.correo_verificado = True
        perfil.save(update_fields=['delegacion', 'correo_verificado'])
        self.rol = rol.objects.create(nombre='Lector de terreno')
        UserRole.objects.create(user=self.usuario, rol=self.rol)
        self.otorgar('movil.tubo')
        self.client.force_login(self.usuario)

        for territorio in (self.centro, self.norte, self.inactiva):
            Compromiso.objects.create(
                vecino='Vecina de prueba', telefono='912345678',
                territorio=territorio, descripcion='Seguimiento de prueba',
                fecha_compromiso=timezone.localdate(),
                responsable=self.usuario if territorio == self.centro else None,
            )

    def otorgar(self, codigo):
        from rolCRUDApp.models import permiso

        self.rol.permisos.add(permiso.objects.get(codigo=codigo))

    def territorios(self, **query):
        response = self.client.get(self.url, query)
        self.assertEqual(response.status_code, 200)
        return {compromiso['territorio_id'] for compromiso in response.json()['compromisos']}

    def test_permiso_web_no_otorga_alcance_global_movil(self):
        self.otorgar('acceso.vision_global')
        self.assertEqual(self.territorios(), {self.centro.pk})
        self.assertEqual(self.client.get(self.url, {'alcance': 'global'}).status_code, 403)

    def test_alcance_local_y_global(self):
        self.otorgar('movil.vision_global')
        self.assertEqual(self.territorios(), {self.centro.pk})
        self.assertEqual(self.territorios(alcance='global'), {self.centro.pk, self.norte.pk})
        self.assertEqual(self.territorios(alcance='global', mine=1), {self.centro.pk})
        self.assertIn('movil.vision_global', self.client.get('/api/me/').json()['mobile_permissions'])

    def test_nueva_vision_global_del_tubo_solo_amplia_lectura(self):
        from agenda_colectiva.models import Compromiso

        for codigo in ('movil.vista_global', 'movil.tubo_editar', 'movil.tubo_gestionar_comentarios'):
            self.otorgar(codigo)
        self.assertIn('movil.vista_global', self.client.get('/api/me/').json()['mobile_permissions'])
        self.assertEqual(self.territorios(alcance='global'), {self.centro.pk, self.norte.pk})
        self.assertEqual(self.territorios(alcance='delegacion', delegacion_id=self.norte.pk), {self.norte.pk})
        remoto = Compromiso.objects.get(territorio=self.norte)
        ruta = f'/api/tubo/compromisos/{remoto.pk}/'
        detalle = self.client.get(ruta).json()['compromiso']
        self.assertEqual(detalle['acciones'], [])
        self.assertEqual(self.client.get(ruta + 'evidencias/').status_code, 200)
        self.assertEqual(self.client.get(ruta + 'comentarios/').status_code, 200)
        self.assertEqual(self.client.get(ruta + 'formulario/').status_code, 404)
        self.assertEqual(self.client.patch(ruta, {}, content_type='application/json').status_code, 404)
        self.assertEqual(self.client.post(ruta + 'comentarios/', {}, content_type='application/json').status_code, 404)
        self.assertEqual(self.client.get(f'/api/tubo/delegaciones/{self.norte.pk}/cumplimiento/').status_code, 200)
        self.assertEqual(self.client.get(f'/api/tubo/delegaciones/{self.norte.pk}/periodo-vigente/').status_code, 200)
        local = Compromiso.objects.get(territorio=self.centro)
        detalle_local = self.client.get(f'/api/tubo/compromisos/{local.pk}/').json()['compromiso']
        self.assertIn('editar', detalle_local['acciones'])

    def test_alcance_local_ignora_delegaciones_autorizadas_y_sesion_web(self):
        perfil = self.usuario.security_profile
        perfil.delegaciones_autorizadas.add(self.norte)
        sesion = self.client.session
        sesion['delegacion_activa_id'] = self.norte.pk
        sesion.save()
        self.otorgar('movil.vision_global')
        self.assertEqual(self.territorios(alcance='local'), {self.centro.pk})

        perfil.delegacion = self.inactiva
        perfil.save(update_fields=['delegacion'])
        self.assertEqual(self.territorios(), set())
        perfil.delegacion = None
        perfil.save(update_fields=['delegacion'])
        self.assertEqual(self.territorios(), set())

    def test_rechaza_seleccion_de_delegacion_y_parametros_ambiguos(self):
        self.otorgar('movil.vision_global')
        for ruta in (
            '?alcance=otro', '?alcance=delegacion', '?alcance=global&delegacion_id=1',
            '?delegacion_id=2', '?delegacion_id=', '?alcance=local&alcance=global',
        ):
            respuesta = self.client.get(self.url + ruta)
            self.assertEqual(respuesta.status_code, 400)
            self.assertEqual(respuesta.json()['error'], 'invalid_scope')
        self.assertEqual(self.client.get('/api/tubo/delegaciones/').status_code, 200)

    def test_vision_global_sola_no_da_acceso_al_tubo(self):
        from rolCRUDApp.models import permiso

        self.otorgar('movil.vision_global')
        self.rol.permisos.remove(permiso.objects.get(codigo='movil.tubo'))
        self.assertEqual(self.client.get(self.url, {'alcance': 'global'}).status_code, 403)

    def test_adjunto_de_otra_delegacion_requiere_alcance_global_movil(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from django.test import override_settings

        from agenda_colectiva.models import Compromiso
        from evidenciasApp.models import Evidencia

        Evidencia.objects.create(
            titulo='Evidencia territorial', responsable='Persona de prueba',
            delegacion=self.norte, compromiso=Compromiso.objects.get(territorio=self.norte),
            imagen='territorio.pdf',
        )
        with TemporaryDirectory() as carpeta, override_settings(MEDIA_ROOT=carpeta):
            Path(carpeta, 'territorio.pdf').write_bytes(b'%PDF prueba')
            self.assertEqual(self.client.get('/media/territorio.pdf').status_code, 404)
            self.otorgar('movil.vision_global')
            respuesta = self.client.get('/media/territorio.pdf')
            self.assertEqual(respuesta.status_code, 200)
            respuesta.close()

    def test_cumplimiento_usa_delegacion_principal_y_omite_filtros_del_tubo(self):
        from agenda_colectiva.models import Compromiso

        self.otorgar('movil.vision_global')
        self.usuario.security_profile.delegaciones_autorizadas.add(self.norte)
        sesion = self.client.session
        sesion['delegacion_activa_id'] = self.norte.pk
        sesion.save()
        original = Compromiso.objects.get(territorio=self.centro)
        Compromiso.objects.create(
            vecino=original.vecino,
            telefono=original.telefono,
            territorio=self.centro,
            descripcion='Compromiso realizado',
            fecha_compromiso=original.fecha_compromiso,
            estado=Compromiso.ESTADO_REALIZADO,
            revision=Compromiso.REVISION_PENDIENTE,
        )

        respuesta = self.client.get('/api/tubo/cumplimiento/', {
            'alcance': 'global', 'delegacion_id': self.norte.pk,
            'estado': 'Pendiente', 'mine': 1,
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), {
            'ok': True, 'estado': 'disponible',
            'delegacion': {'id': self.centro.pk, 'nombre': self.centro.nombre},
            'total': 2, 'realizados': 1, 'porcentaje': 50.0,
        })

    def test_cumplimiento_distingue_cero_sin_compromisos_y_sin_delegacion(self):
        from agenda_colectiva.models import Compromiso

        url = '/api/tubo/cumplimiento/'
        respuesta = self.client.get(url).json()
        self.assertEqual((respuesta['estado'], respuesta['porcentaje']), ('disponible', 0.0))

        Compromiso.objects.filter(territorio=self.centro).delete()
        self.assertEqual(self.client.get(url).json(), {
            'ok': True, 'estado': 'sin_compromisos',
            'delegacion': {'id': self.centro.pk, 'nombre': self.centro.nombre},
            'total': 0, 'realizados': 0, 'porcentaje': None,
        })

        perfil = self.usuario.security_profile
        for delegacion in (self.inactiva, None):
            perfil.delegacion = delegacion
            perfil.save(update_fields=['delegacion'])
            self.assertEqual(self.client.get(url).json(), {
                'ok': True, 'estado': 'sin_delegacion', 'delegacion': None,
                'total': 0, 'realizados': 0, 'porcentaje': None,
            })

    def test_cumplimiento_exige_sesion_correo_verificado_y_permiso_del_tubo(self):
        from rolCRUDApp.models import permiso

        url = '/api/tubo/cumplimiento/'
        perfil = self.usuario.security_profile
        perfil.correo_verificado = False
        perfil.save(update_fields=['correo_verificado'])
        self.assertEqual(self.client.get(url).json()['error'], 'email_not_verified')

        perfil.correo_verificado = True
        perfil.save(update_fields=['correo_verificado'])
        self.otorgar('movil.vision_global')
        self.rol.permisos.remove(permiso.objects.get(codigo='movil.tubo'))
        respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(respuesta.json()['error'], 'permission_denied')

        self.client.logout()
        respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 401)
        self.assertEqual(respuesta.json()['error'], 'authentication_required')

    def test_selector_y_cumplimiento_comparten_alcance(self):
        selector = '/api/tubo/delegaciones/'
        norte = f'/api/tubo/delegaciones/{self.norte.pk}/cumplimiento/'
        self.assertEqual(self.client.get(norte).status_code, 404)
        self.otorgar('movil.vision_global')
        self.assertEqual(self.territorios(alcance='delegacion', delegacion_id=self.norte.pk), {self.norte.pk})
        self.assertEqual(self.client.get(norte).json()['delegacion']['id'], self.norte.pk)
        self.assertEqual(self.client.get(selector).json()['delegaciones'], [
            {'id': self.centro.pk, 'nombre': 'Centro', 'es_principal': True},
            {'id': self.norte.pk, 'nombre': 'Norte', 'es_principal': False},
        ])
        self.assertEqual(self.client.get('/api/tubo/periodo-vigente/').json()['estado'], 'sin_periodo')
        self.assertEqual(self.client.get('/api/me/').json()['user']['delegacion_principal']['id'], self.centro.pk)

    def test_alta_y_edicion_global_con_conflicto_de_version(self):
        from datetime import timedelta
        from django.utils import timezone
        from agenda_colectiva.models import Compromiso

        datos = {
            'vecino': 'Vecina de prueba', 'telefono': '912345678',
            'descripcion': 'Solicitud de seguimiento territorial',
            'territorio_id': self.norte.pk,
            'fecha_compromiso': (timezone.localdate() + timedelta(days=5)).isoformat(),
        }
        self.otorgar('movil.tubo_crear')
        self.otorgar('movil.tubo_editar')
        self.assertEqual(self.client.post('/api/tubo/compromisos/', datos, content_type='application/json').status_code, 404)
        self.otorgar('movil.vision_global')
        alta = self.client.post('/api/tubo/compromisos/', datos, content_type='application/json')
        self.assertEqual(alta.status_code, 201, alta.content)
        registro = alta.json()['compromiso']
        url = f"/api/tubo/compromisos/{registro['id']}/"
        cambio = {'version': registro['version'], 'descripcion': 'Descripción actualizada desde Android'}
        self.assertEqual(self.client.patch(url, cambio, content_type='application/json').status_code, 200)
        self.assertEqual(Compromiso.objects.get(pk=registro['id']).descripcion, cambio['descripcion'])
        conflicto = self.client.patch(url, cambio, content_type='application/json')
        self.assertEqual(conflicto.status_code, 409)
        self.assertEqual(conflicto.json()['error'], 'version_conflict')

    def test_edicion_conserva_responsable_no_elegible_solo_en_territorio_actual(self):
        from django.contrib.auth import get_user_model

        from agenda_colectiva.models import Compromiso

        self.otorgar('movil.tubo_editar')
        self.otorgar('movil.tubo_reasignar')
        self.otorgar('movil.vision_global')
        responsable = get_user_model().objects.create_user(username='responsable-anterior', is_active=False)
        compromiso = Compromiso.objects.get(territorio=self.centro)
        Compromiso.objects.filter(pk=compromiso.pk).update(responsable=responsable)
        url = f'/api/tubo/compromisos/{compromiso.pk}/'

        formulario = self.client.get(url + 'formulario/')
        self.assertEqual(formulario.status_code, 200, formulario.content)
        opcion = next(c for c in formulario.json()['catalogos']['responsables'] if c['id'] == responsable.pk)
        self.assertTrue(opcion['solo_conservar'])
        cambio = {'version': compromiso.version, 'descripcion': 'Descripción actualizada por Android'}
        respuesta = self.client.patch(url, cambio, content_type='application/json')
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        compromiso.refresh_from_db()
        self.assertEqual(compromiso.responsable_id, responsable.pk)
        cambio = {'version': compromiso.version, 'territorio_id': self.norte.pk}
        self.assertEqual(self.client.patch(url, cambio, content_type='application/json').status_code, 400)
        otro = Compromiso.objects.get(territorio=self.norte)
        otro_url = f'/api/tubo/compromisos/{otro.pk}/formulario/'
        self.assertEqual(self.client.get(otro_url, {'responsable_id': responsable.pk}).status_code, 400)

    def test_busqueda_filtra_por_folio_nombre_rut_y_telefono_dentro_del_alcance(self):
        from django.utils import timezone

        from agenda_colectiva.models import Compromiso
        from atencion_social.models import CasoSocial
        from vecinosApp.models import Vecino

        vecino = Vecino.objects.create(nombre='María Álvarez', rut='12.345.678-5', territorio=self.centro)
        caso = CasoSocial.objects.create(nombre_vecino='María Álvarez', rut_vecino='11.222.333-4', delegacion=self.centro)
        propio = Compromiso.objects.get(territorio=self.centro)
        Compromiso.objects.filter(pk=propio.pk).update(
            vecino=vecino.nombre, vecino_padron=vecino, caso_social=caso, telefono='+56 9 8765-4321',
        )
        homonimo = Compromiso.objects.create(
            vecino=vecino.nombre, territorio=self.centro, telefono='911111111', fecha_compromiso=timezone.localdate(),
        )
        Compromiso.objects.filter(territorio=self.norte).update(vecino=vecino.nombre)
        for consulta in (f'COMP {propio.pk}', '12.345.678-5', '123456', '11.222.333-4', '112223',
                         '987654321', '+56 9 8765-4321', '8765-43'):
            with self.subTest(consulta=consulta):
                datos = self.client.get(self.url, {'q': consulta}).json()
                self.assertEqual(datos['busqueda'], {'aplicada': True, 'consulta': consulta})
                self.assertEqual([c['id'] for c in datos['compromisos']], [propio.pk])
                self.assertNotIn('rut', datos['compromisos'][0])
                self.assertNotIn('telefono', datos['compromisos'][0])
        datos = self.client.get(self.url, {'q': 'maria alv'}).json()
        self.assertEqual({c['id'] for c in datos['compromisos']}, {propio.pk, homonimo.pk})
        self.otorgar('movil.vision_global')
        parametros = {'q': 'maria', 'alcance': 'global', 'mine': 1, 'estado': propio.estado}
        datos = self.client.get(self.url, parametros).json()
        self.assertEqual([c['id'] for c in datos['compromisos']], [propio.pk])
        externo = self.client.get(self.url, {'q': 'maria', 'alcance': 'delegacion', 'delegacion_id': self.norte.pk}).json()
        self.assertEqual([c['territorio_id'] for c in externo['compromisos']], [self.norte.pk])

    def test_comentarios_propios_y_moderacion_en_otra_delegacion(self):
        from agenda_colectiva.models import Compromiso

        propio = Compromiso.objects.get(territorio=self.centro)
        ajeno = Compromiso.objects.get(territorio=self.norte)
        self.otorgar('movil.tubo_comentar_propios')
        self.otorgar('movil.vision_global')
        propia = f'/api/tubo/compromisos/{propio.pk}/comentarios/'
        externa = f'/api/tubo/compromisos/{ajeno.pk}/comentarios/'
        datos = {'texto': 'Comentario de prueba'}
        self.assertEqual(self.client.post(externa, datos, content_type='application/json').status_code, 403)
        nuevo = self.client.post(propia, datos, content_type='application/json')
        self.assertEqual(nuevo.status_code, 201, nuevo.content)
        creado = nuevo.json()['comentario']
        self.assertTrue(creado['puede_retirar'])
        otro = propio.comentarios.create(contenido='Comentario de otra persona')
        comentarios = {c['id']: c for c in self.client.get(propia).json()['comentarios']}
        self.assertTrue(comentarios[creado['id']]['puede_retirar'])
        self.assertFalse(comentarios[otro.pk]['puede_retirar'])
        self.assertEqual(self.client.delete(f"{propia}{otro.pk}/").status_code, 403)
        self.assertEqual(self.client.delete(f"{propia}{creado['id']}/").status_code, 200)
        self.otorgar('movil.tubo_gestionar_comentarios')
        self.assertEqual(self.client.post(externa, datos, content_type='application/json').status_code, 201)

    def test_lote_parcial_y_retiro_versionado(self):
        from io import BytesIO
        from tempfile import TemporaryDirectory

        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        from PIL import Image

        from agenda_colectiva.models import Compromiso

        compromiso = Compromiso.objects.get(territorio=self.centro)
        self.otorgar('movil.tubo_adjuntar')
        url = f'/api/tubo/compromisos/{compromiso.pk}/evidencias/'
        imagen = BytesIO()
        Image.new('RGB', (2, 2)).save(imagen, format='PNG')
        with TemporaryDirectory() as carpeta, override_settings(MEDIA_ROOT=carpeta):
            respuesta = self.client.post(url, {'version': compromiso.version, 'imagen': [
                SimpleUploadedFile('valida.png', imagen.getvalue()),
                SimpleUploadedFile('invalida.png', b'no es una imagen'),
            ]})
            self.assertEqual(respuesta.status_code, 200, respuesta.content)
            datos = respuesta.json()
            self.assertEqual([x['estado'] for x in datos['resultados']], ['guardado', 'rechazado'])
            archivo = self.client.get(url).json()['evidencias'][0]
            self.assertTrue(archivo['puede_retirar'])
            retiro = self.client.delete(f"{url}{archivo['id']}/", HTTP_IF_MATCH=f'"{datos["version"]}"')
            self.assertEqual(retiro.status_code, 200)
            self.assertEqual(self.client.get(url).json()['evidencias'], [])

    def test_acciones_propias_siguen_al_responsable_en_tarjetas_y_escrituras(self):
        from agenda_colectiva.models import Compromiso

        propio = Compromiso.objects.get(territorio=self.centro)
        ajeno = Compromiso.objects.get(territorio=self.norte)
        for accion in ('editar_propios', 'mover_propios', 'retirar_propios', 'evidencias_propias'):
            codigo = f'movil.tubo_{accion}'
            self.otorgar(codigo)
            self.assertIn(codigo, self.client.get('/api/me/').json()['mobile_permissions'])
        url_ajeno = f'/api/tubo/compromisos/{ajeno.pk}/'
        self.assertEqual(self.client.get(url_ajeno + 'formulario/').status_code, 404)
        self.otorgar('movil.vision_global')

        tarjetas = {c['id']: c for c in self.client.get(self.url, {'alcance': 'global'}).json()['compromisos']}
        self.assertEqual(set(tarjetas[propio.pk]['acciones']), {'editar', 'mover', 'retirar', 'adjuntar'})
        self.assertTrue(tarjetas[propio.pk]['estados_disponibles'])
        self.assertEqual(tarjetas[ajeno.pk]['acciones'], [])
        self.assertEqual(self.client.get(url_ajeno + 'formulario/').status_code, 403)
        self.assertEqual(self.client.post(url_ajeno + 'estado/', {}, content_type='application/json').status_code, 403)
        self.assertEqual(self.client.delete(url_ajeno).status_code, 403)

        url_propio = f'/api/tubo/compromisos/{propio.pk}/'
        self.assertEqual(self.client.get(url_propio + 'formulario/').status_code, 200)
        cambio = {'version': propio.version, 'responsable_id': None}
        self.assertEqual(self.client.patch(url_propio, cambio, content_type='application/json').status_code, 403)
        Compromiso.objects.filter(pk=propio.pk).update(responsable=None)
        cambio = {'version': propio.version, 'descripcion': 'Esta edición debe rechazarse'}
        self.assertEqual(self.client.patch(url_propio, cambio, content_type='application/json').status_code, 403)

    def test_carga_individual_usa_permisos_del_tubo_solo_para_compromisos(self):
        from io import BytesIO
        from tempfile import TemporaryDirectory

        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        from PIL import Image

        from agenda_colectiva.models import Compromiso
        from evidenciasApp.models import Evidencia
        from rolCRUDApp.models import permiso

        propio = Compromiso.objects.get(territorio=self.centro)
        ajeno = Compromiso.objects.get(territorio=self.norte)
        imagen = BytesIO()
        Image.new('RGB', (2, 2)).save(imagen, format='PNG')

        def subir(**campos):
            return self.client.post('/api/evidencias/', {
                'titulo': 'Fotografía de prueba',
                'imagen': SimpleUploadedFile('prueba.png', imagen.getvalue()),
                **campos,
            })

        self.otorgar('movil.subir_evidencias')
        self.otorgar('movil.adjuntar_global')
        self.otorgar('movil.vision_global')
        with TemporaryDirectory() as carpeta, override_settings(MEDIA_ROOT=carpeta):
            self.assertEqual(subir(compromiso=propio.pk).status_code, 403)
            sin_compromiso = subir()
            self.assertEqual(sin_compromiso.status_code, 201, sin_compromiso.content)
            self.otorgar('movil.tubo_evidencias_propias')
            self.assertEqual(subir(compromiso_id=ajeno.pk).status_code, 403)
            self.rol.permisos.remove(permiso.objects.get(codigo='movil.subir_evidencias'))
            self.assertEqual(subir().status_code, 403)
            carga = subir(compromiso_id=propio.pk)
            self.assertEqual(carga.status_code, 201, carga.content)

        adjunto = Evidencia.objects.get(pk=carga.json()['id'])
        self.assertEqual(adjunto.compromiso_id, propio.pk)
        Evidencia.objects.filter(pk=adjunto.pk).update(subido_por=None)
        propio.refresh_from_db()
        url = f'/api/tubo/compromisos/{propio.pk}/evidencias/'
        Compromiso.objects.filter(pk=propio.pk).update(estado=Compromiso.ESTADO_REALIZADO)
        self.assertFalse(self.client.get(url).json()['evidencias'][0]['puede_retirar'])
        bloqueo = self.client.delete(f'{url}{adjunto.pk}/', HTTP_IF_MATCH=f'"{propio.version}"')
        self.assertEqual(bloqueo.json()['error'], 'evidence_required')
        Compromiso.objects.filter(pk=propio.pk).update(estado=Compromiso.ESTADO_INGRESADO)
        retiro = self.client.delete(f'{url}{adjunto.pk}/', HTTP_IF_MATCH=f'"{propio.version}"')
        self.assertEqual(retiro.status_code, 200, retiro.content)

    def test_catalogos_paginados_y_contacto_social_por_seleccion(self):
        from django.test import override_settings

        from atencion_social.models import CasoSocial
        from vecinosApp.models import Vecino

        self.otorgar('movil.tubo_buscar_vecinos')
        self.otorgar('movil.social')
        for indice in range(16):
            Vecino.objects.create(
                nombre=f'Vecina de prueba {indice:02}', rut=f'{20000000 + indice}-0',
                territorio=self.centro, telefono='912345678',
            )
            CasoSocial.objects.create(
                nombre_vecino=f'Persona de prueba {indice:02}', rut_vecino=f'{20000000 + indice}-0',
                delegacion=self.centro, telefono='912345678',
            )
        casos = '/api/tubo/origenes/casos/'
        for ruta, tamano in (('/api/tubo/vecinos/', 10), (casos, 15)):
            primera = self.client.get(ruta).json()
            segunda = self.client.get(ruta, {'pagina': primera['paginacion']['siguiente']}).json()
            self.assertEqual(len(primera['resultados']), tamano)
            self.assertEqual(len(segunda['resultados']), 16 - tamano)
            self.assertIsNone(segunda['paginacion']['siguiente'])
            self.assertEqual(self.client.get(ruta, {'pagina': 0}).status_code, 400)
            self.assertEqual(self.client.get(ruta, {'pagina': 3}).status_code, 404)
            self.assertEqual(self.client.get(ruta, {'q': 'prueba 15'}).json()['resultados'][0]['nombre'][-2:], '15')

        caso = CasoSocial.objects.filter(delegacion=self.centro).latest('pk')
        self.assertNotIn('telefono', self.client.get(casos).json()['resultados'][0])
        contacto = f'{casos}{caso.pk}/contacto/'
        with override_settings(API_MASK_PII=True):
            self.assertEqual(self.client.get(contacto).json()['contacto']['telefono'], '912345678')
            detalle_social = self.client.get(f'/api/social/casos/{caso.pk}/').json()
            self.assertNotEqual(detalle_social['case']['phone'], '912345678')
        self.assertEqual(self.client.get(contacto, {'territorio_id': self.norte.pk}).status_code, 404)

    def test_actividad_informa_contacto_y_bloquea_origen_incompleto(self):
        from datetime import timedelta

        from django.utils import timezone

        from ActividadesApp.models import Actividad
        from ficha_desempeno.models import Funcionario

        self.otorgar('movil.tubo_vincular_actividad')
        self.otorgar('movil.tubo_crear')
        funcionario = Funcionario.objects.create(
            nombre='Funcionario de prueba', cuenta=self.usuario, delegacion=self.centro,
        )
        actividad = Actividad.objects.create(
            cuenta=self.usuario, funcionario=funcionario, contacto='Vecina de prueba',
            telefono='912345678', descripcion='Seguimiento comunitario',
        )
        url = '/api/tubo/origenes/actividades/'
        opcion = self.client.get(url).json()['resultados'][0]
        self.assertTrue(opcion['seleccionable'])
        self.assertIsNone(opcion['vecino_id'])
        self.assertEqual((opcion['vecino_nombre'], opcion['telefono']), ('Vecina de prueba', '912345678'))

        Actividad.objects.filter(pk=actividad.pk).update(telefono='')
        self.assertFalse(self.client.get(url).json()['resultados'][0]['seleccionable'])
        resultado = self.client.post('/api/tubo/compromisos/', {
            'actividad_origen_id': actividad.pk, 'territorio_id': self.centro.pk,
            'vecino': 'Vecina de prueba', 'telefono': '912345678',
            'descripcion': 'Seguimiento comunitario',
            'fecha_compromiso': (timezone.localdate() + timedelta(days=5)).isoformat(),
        }, content_type='application/json')
        self.assertEqual(resultado.status_code, 400)
        self.assertIn('actividad_origen_id', resultado.json()['campos'])

    def test_formulario_local_y_csrf_de_escritura(self):
        from django.test import Client

        self.otorgar('movil.tubo_crear')
        url = '/api/tubo/formulario/'
        respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.assertEqual(respuesta.json()['catalogos']['territorios'], [
            {'id': self.centro.pk, 'nombre': self.centro.nombre},
        ])
        self.assertNotIn('responsable_id', respuesta.json()['campos_editables'])
        protegido = Client(enforce_csrf_checks=True)
        protegido.force_login(self.usuario)
        respuesta = protegido.post('/api/tubo/compromisos/', {}, content_type='application/json')
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(respuesta.json()['error'], 'csrf_failed')
        token = protegido.get('/api/csrf/').json()['csrf_token']
        respuesta = protegido.post(
            '/api/tubo/compromisos/', {}, content_type='application/json', HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(respuesta.json()['error'], 'validation_error')


class RegistroActividadesMovilTests(TestCase):
    def setUp(self):
        from datetime import timedelta

        from django.contrib.auth import get_user_model
        from django.utils import timezone

        from ActividadesApp.models import Actividad, EvidenciaActividad
        from configurarMetasApp.models import Periodo
        from ficha_desempeno.models import Funcionario
        from gestion_institucional.models import Delegacion
        from gestorPeriodosApp.models import InstanciaProgramacion, ProgramacionPeriodo
        from rolCRUDApp.models import UserRole, permiso, rol

        self.centro = Delegacion.objects.create(nombre='Centro')
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.usuario = get_user_model().objects.create_user(username='terreno')
        perfil = self.usuario.security_profile
        perfil.correo_verificado = True
        perfil.delegacion = self.centro
        perfil.save()
        self.rol = rol.objects.create(nombre='Registro móvil')
        UserRole.objects.create(user=self.usuario, rol=self.rol)
        self.rol.permisos.add(permiso.objects.get(codigo='movil.actividades'))
        self.client.force_login(self.usuario)

        otra_cuenta = get_user_model().objects.create_user(username='segundo')
        funcionario = Funcionario.objects.create(nombre='Funcionario Centro', cuenta=self.usuario, delegacion=self.centro)
        otro = Funcionario.objects.create(nombre='Funcionario Norte', cuenta=otra_cuenta, delegacion=self.norte)
        hoy = timezone.localdate()
        inicio = hoy - timedelta(days=10)
        periodo = Periodo.objects.create(nombre='Medición trimestral vigente', fecha_inicio=inicio, fecha_fin=hoy)
        actual = InstanciaProgramacion.objects.create(periodo=periodo, numero=2)
        anterior = InstanciaProgramacion.objects.create(periodo=periodo, numero=1)
        for delegacion in (self.centro, self.norte):
            ProgramacionPeriodo.objects.create(
                periodo=periodo, instancia=actual, delegacion=delegacion, estado=ProgramacionPeriodo.ESTADO_ACTIVO,
                inicio_real=inicio, fecha_inicio=inicio, fecha_fin=hoy,
            )
            ProgramacionPeriodo.objects.create(
                periodo=periodo, instancia=anterior, delegacion=delegacion, estado=ProgramacionPeriodo.ESTADO_CERRADO,
                inicio_real=inicio - timedelta(days=10), fecha_inicio=inicio - timedelta(days=10),
                fecha_fin=inicio - timedelta(days=1), cierre_real=inicio - timedelta(days=1),
            )
        self.anterior = anterior
        base = {'contacto': 'Vecina de prueba', 'telefono': '912345678', 'descripcion': 'Gestión comunitaria de prueba'}
        self.propia = Actividad.objects.create(
            **base, cuenta=self.usuario, funcionario=funcionario, fecha=hoy,
            estado=Actividad.ESTADO_APROBADA, observacion_verificacion='Revisión de prueba',
        )
        self.ajena = Actividad.objects.create(**base, cuenta=otra_cuenta, funcionario=otro, fecha=hoy)
        self.historica = Actividad.objects.create(
            **base, cuenta=self.usuario, funcionario=funcionario, fecha=inicio - timedelta(days=1),
        )
        EvidenciaActividad.objects.create(
            actividad=self.propia, subido_por=self.usuario, archivo='evidencias/actividades/prueba.pdf',
        )

    def test_alcance_propio_y_detalle_con_telefono(self):
        lista = self.client.get('/api/actividades/').json()
        self.assertEqual(lista['paginacion'], {'pagina': 1, 'por_pagina': 20, 'siguiente': None})
        self.assertEqual([a['id'] for a in lista['resultados']], [self.propia.pk])
        actividad = lista['resultados'][0]
        self.assertNotIn('telefono', actividad)
        self.assertEqual(actividad['estado'], 'Aprobada')
        self.assertEqual(actividad['comentario_verificador'], 'Revisión de prueba')
        self.assertEqual(actividad['evidencias'][0]['nombre'], 'prueba.pdf')
        self.assertNotIn('url', actividad['evidencias'][0])
        detalle = self.client.get(f'/api/actividades/{self.propia.pk}/')
        self.assertEqual(detalle.json()['actividad']['telefono'], '912345678')
        self.assertIn('no-store', detalle['Cache-Control'])
        for registro in (self.ajena, self.historica):
            self.assertEqual(self.client.get(f'/api/actividades/{registro.pk}/').status_code, 404)
        self.assertEqual(self.client.get('/api/actividades/', {'alcance': 'global'}).status_code, 403)
        self.assertEqual(self.client.get('/api/actividades/', {'instancia_id': self.anterior.pk}).status_code, 403)
        self.assertEqual(self.client.post('/api/actividades/').status_code, 403)

    def test_descarga_adjunto_visible_sin_permiso_de_bandeja(self):
        from django.core.files.base import ContentFile
        from tempfile import TemporaryDirectory

        evidencia = self.propia.evidencias.get()
        with TemporaryDirectory() as directorio, self.settings(MEDIA_ROOT=directorio):
            evidencia.archivo.save('prueba.pdf', ContentFile(b'%PDF-1.4 documento de prueba'))
            detalle = self.client.get(f'/api/actividades/{self.propia.pk}/').json()
            url = detalle['actividad']['evidencias'][0]['url']
            respuesta = self.client.get(url)
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(respuesta['Content-Type'], 'application/pdf')
            self.assertIn('attachment;', respuesta['Content-Disposition'])
            self.assertIn('private', respuesta['Cache-Control'])
            self.assertIn('no-store', respuesta['Cache-Control'])
            self.assertEqual(b''.join(respuesta.streaming_content), b'%PDF-1.4 documento de prueba')
            self.client.logout()
            self.assertEqual(self.client.get(url).status_code, 401)

    def test_descarga_respeta_actividad_adjunto_y_permisos(self):
        from ActividadesApp.models import EvidenciaActividad
        from rolCRUDApp.models import permiso

        ajeno = EvidenciaActividad.objects.create(
            actividad=self.ajena, subido_por=self.ajena.cuenta, archivo='ajeno.pdf',
        )
        base = f'/api/actividades/{self.propia.pk}/evidencias/'
        self.assertEqual(self.client.get(f'{base}{ajeno.pk}/archivo/').status_code, 404)
        self.assertEqual(self.client.get(
            f'/api/actividades/{self.ajena.pk}/evidencias/{ajeno.pk}/archivo/',
        ).status_code, 404)
        url = f'{base}{self.propia.evidencias.get().pk}/archivo/'
        self.assertEqual(self.client.get(url, {'alcance': 'otro'}).status_code, 400)
        self.assertEqual(self.client.get(url).status_code, 404)  # El archivo físico no existe.
        self.rol.permisos.remove(permiso.objects.get(codigo='movil.actividades'))
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_descarga_historica_conserva_el_contexto_del_detalle(self):
        from django.core.files.base import ContentFile
        from tempfile import TemporaryDirectory
        from urllib.parse import parse_qs, urlsplit

        from ActividadesApp.models import EvidenciaActividad
        from rolCRUDApp.models import permiso

        with TemporaryDirectory() as directorio, self.settings(MEDIA_ROOT=directorio):
            evidencia = EvidenciaActividad(actividad=self.historica, subido_por=self.usuario)
            evidencia.archivo.save('historica.pdf', ContentFile(b'%PDF-1.4 archivo historico'))
            self.otorgar_actividad('vision_global')
            filtros = {
                'alcance': 'delegacion', 'delegacion_id': self.centro.pk, 'instancia_id': self.anterior.pk,
            }
            detalle = self.client.get(f'/api/actividades/{self.historica.pk}/', filtros).json()
            url = detalle['actividad']['evidencias'][0]['url']
            self.assertEqual(parse_qs(urlsplit(url).query), {k: [str(v)] for k, v in filtros.items()})
            respuesta = self.client.get(url)
            self.assertEqual(respuesta.status_code, 200)
            respuesta.close()
            self.assertEqual(self.client.get(urlsplit(url).path).status_code, 404)
            self.rol.permisos.remove(permiso.objects.get(codigo='movil.actividades_vision_global'))
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_nueva_vision_global_de_actividades_es_vigente_y_de_solo_lectura(self):
        from rolCRUDApp.models import permiso

        self.rol.permisos.add(*permiso.objects.filter(codigo__in=(
            'movil.vista_global', 'movil.actividades_editar_visibles',
        )))
        consulta = f'?alcance=delegacion&delegacion_id={self.norte.pk}'
        catalogos = self.client.get('/api/actividades/catalogos/?alcance=global').json()
        self.assertEqual(catalogos['periodos'], [])
        self.assertEqual({d['id'] for d in catalogos['delegaciones']}, {self.centro.pk, self.norte.pk})
        lista = self.client.get('/api/actividades/' + consulta).json()['resultados']
        self.assertEqual([fila['id'] for fila in lista], [self.ajena.pk])
        self.assertEqual(lista[0]['acciones'], [])
        ruta = f'/api/actividades/{self.ajena.pk}/'
        self.assertEqual(self.client.get(ruta + consulta).status_code, 200)
        self.assertEqual(self.client.get(ruta + 'formulario/' + consulta).status_code, 403)
        self.assertEqual(self.client.patch(ruta + consulta, {}, content_type='application/json').status_code, 403)
        self.assertEqual(self.client.get(
            f'/api/actividades/?alcance=global&instancia_id={self.anterior.pk}',
        ).status_code, 403)

    def test_vision_global_filtra_por_delegacion_y_por_instancia_cerrada(self):
        from rolCRUDApp.models import permiso

        self.rol.permisos.add(permiso.objects.get(codigo='movil.actividades_vision_global'))
        catalogo = self.client.get('/api/actividades/catalogos/', {'alcance': 'global'}).json()
        self.assertEqual([d['id'] for d in catalogo['delegaciones']], [self.centro.pk, self.norte.pk])
        self.assertEqual([p['instancia_id'] for p in catalogo['periodos']], [self.anterior.pk])
        filtro = {'alcance': 'delegacion', 'delegacion_id': self.norte.pk}
        lista = self.client.get('/api/actividades/', filtro).json()
        self.assertEqual([a['id'] for a in lista['resultados']], [self.ajena.pk])
        self.assertEqual(self.client.get(f'/api/actividades/{self.propia.pk}/', filtro).status_code, 404)
        filtro = {'alcance': 'global', 'instancia_id': self.anterior.pk}
        lista = self.client.get('/api/actividades/', filtro).json()
        self.assertEqual([a['id'] for a in lista['resultados']], [self.historica.pk])
        self.assertEqual(self.client.get(f'/api/actividades/{self.historica.pk}/', filtro).status_code, 200)
        permisos = self.client.get('/api/me/').json()['mobile_permissions']
        self.assertIn('movil.actividades', permisos)
        self.assertIn('movil.actividades_vision_global', permisos)
        self.assertNotIn('movil.tubo', permisos)
        self.rol.permisos.remove(permiso.objects.get(codigo='movil.actividades'))
        self.assertEqual(self.client.get('/api/actividades/', filtro).status_code, 403)


    def otorgar_actividad(self, *acciones):
        from rolCRUDApp.models import permiso

        self.rol.permisos.add(*permiso.objects.filter(
            codigo__in=[f'movil.actividades_{accion}' for accion in acciones],
        ))

    def test_alta_y_edicion_vinculan_compromiso_ajeno_sin_reasignar(self):
        from django.utils import timezone

        from ActividadesApp.models import Actividad
        from agenda_colectiva.models import Compromiso
        from vecinosApp.models import Vecino

        self.otorgar_actividad('crear', 'editar_propias', 'buscar_vecinos')
        compromiso = Compromiso.objects.create(
            vecino='Vecina del compromiso', telefono='987654321', territorio=self.centro,
            fecha_compromiso=timezone.localdate(), responsable=self.ajena.cuenta,
        )
        vecino = Vecino.objects.create(nombre='Vecino de prueba', rut='12345678-5', territorio=self.centro, telefono='912345678')
        datos = {
            'fecha': timezone.localdate().isoformat(), 'descripcion': 'Seguimiento comunitario de prueba',
            'vecino_id': vecino.pk, 'compromiso_id': compromiso.pk,
        }
        url = '/api/actividades/'
        self.assertEqual(self.client.get(url + 'formulario/').status_code, 200)
        self.assertEqual(self.client.get(url + 'vecinos/').json()['resultados'][0]['id'], vecino.pk)
        self.assertEqual(self.client.post(url, datos, content_type='application/json').status_code, 400)
        self.otorgar_actividad('vincular_compromisos_ajenos')
        self.assertEqual(self.client.get(url + 'compromisos/').json()['resultados'][0]['id'], compromiso.pk)
        alta = self.client.post(url, datos, content_type='application/json')
        self.assertEqual(alta.status_code, 201, alta.content)
        respuesta = alta.json()['actividad']
        actividad = Actividad.objects.get(pk=respuesta['id'])
        self.assertEqual(actividad.cuenta_id, self.usuario.pk)
        self.assertIsNone(actividad.vecino_id)
        self.assertEqual((actividad.contacto, actividad.telefono), (compromiso.vecino, compromiso.telefono))
        url = f'{url}{actividad.pk}/'
        cambio = {'version': respuesta['version'], 'compromiso_id': None}
        self.assertEqual(self.client.patch(url, cambio, content_type='application/json').status_code, 400)
        cambio['vecino_id'] = vecino.pk
        edicion = self.client.patch(url, cambio, content_type='application/json')
        self.assertEqual(edicion.status_code, 200, edicion.content)
        self.assertEqual(edicion.json()['actividad']['contacto'], vecino.nombre)
        self.assertEqual(self.client.patch(url, cambio, content_type='application/json').json()['error'], 'version_conflict')

    def test_evidencias_parciales_y_papelera_por_alcance_y_estado(self):
        from tempfile import TemporaryDirectory

        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings

        from ActividadesApp.models import Actividad

        self.otorgar_actividad('evidencias_propias', 'retirar_propias')
        Actividad.objects.filter(pk=self.propia.pk).update(estado=Actividad.ESTADO_PENDIENTE)
        url = f'/api/actividades/{self.propia.pk}/'
        detalle = self.client.get(url).json()['actividad']
        with TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            carga = self.client.post(url + 'evidencias/', {
                'version': detalle['version'], 'archivos': [
                    SimpleUploadedFile('valido.txt', b'Documento de prueba'),
                    SimpleUploadedFile('invalido.pdf', b'No es un documento PDF'),
                ],
            })
            self.assertEqual(carga.status_code, 200, carga.content)
            datos = carga.json()
            self.assertEqual([r['estado'] for r in datos['resultados']], ['guardado', 'rechazado'])
            documento = next(e for e in datos['evidencias'] if e['nombre'] == 'prueba.pdf')
            version = datos['version']
            with self.captureOnCommitCallbacks(execute=True):
                retiro = self.client.delete(
                    f"{url}evidencias/{documento['id']}/", HTTP_IF_MATCH=f'"{version}"',
                )
            self.assertEqual(retiro.status_code, 200, retiro.content)
            self.assertEqual(len(retiro.json()['evidencias']), 1)
        nueva = retiro.json()['version']
        self.assertEqual(self.client.delete(url, HTTP_IF_MATCH=f'"{version}"').status_code, 409)
        self.assertEqual(self.client.delete(url, HTTP_IF_MATCH=f'"{nueva}"').status_code, 200)
        self.assertFalse(Actividad.objects.filter(pk=self.propia.pk).exists())

    def test_alta_delegada_sin_ficha_y_papelera_aprobada_son_permisos_distintos(self):
        from django.utils import timezone

        from ActividadesApp.models import Actividad
        from ficha_desempeno.models import Funcionario
        from rolCRUDApp.models import permiso
        from vecinosApp.models import Vecino

        usuario_sin_ficha = self.usuario.__class__.objects.create_user(username='coordinador-prueba')
        perfil = usuario_sin_ficha.security_profile
        perfil.correo_verificado = True
        perfil.save()
        from rolCRUDApp.models import UserRole

        UserRole.objects.create(user=usuario_sin_ficha, rol=self.rol)
        self.client.force_login(usuario_sin_ficha)
        self.otorgar_actividad('crear', 'elegir_delegacion')
        self.rol.permisos.add(permiso.objects.get(codigo='movil.actividades_vision_global'))

        ruta = '/api/actividades/'
        self.assertIsNone(self.client.get(ruta + 'formulario/').json()['valores']['delegacion_id'])
        vecino = Vecino.objects.create(nombre='Vecino de prueba', rut='12345678-5', territorio=self.centro,
                                      telefono='912345678')
        entrada = {'fecha': timezone.localdate().isoformat(), 'descripcion': 'Actividad desde coordinación',
                   'delegacion_id': self.centro.pk, 'funcionario_id': self.propia.funcionario_id, 'vecino_id': vecino.pk}
        self.assertEqual(self.client.post(ruta, entrada, content_type='application/json').status_code, 400)
        self.otorgar_actividad('asignar_funcionario')
        alta = self.client.post(ruta, entrada, content_type='application/json')
        self.assertEqual(alta.status_code, 201, alta.content)
        self.assertEqual(Actividad.objects.get(pk=alta.json()['actividad']['id']).registrado_por_id, usuario_sin_ficha.pk)

        self.otorgar_actividad('retirar_visibles')
        Funcionario.objects.filter(pk=self.propia.funcionario_id).update(avance_actual=3)
        Actividad.objects.filter(pk=self.propia.pk).update(avance_aplicado=True, cantidad=2)
        registro = f'{ruta}{self.propia.pk}/?alcance=global'
        version = self.client.get(registro).json()['actividad']['version']
        self.assertEqual(self.client.delete(registro, HTTP_IF_MATCH=f'"{version}"').status_code, 403)
        self.otorgar_actividad('retirar_aprobadas')
        self.assertEqual(self.client.delete(registro, HTTP_IF_MATCH=f'"{version}"').status_code, 200)
        self.assertEqual(self.client.delete(registro, HTTP_IF_MATCH=f'"{version}"').status_code, 404)
        self.assertEqual(Funcionario.objects.get(pk=self.propia.funcionario_id).avance_actual, 1)


    def test_catalogos_de_edicion_separan_delegacion_de_origen_y_destino(self):
        from django.utils import timezone

        from ActividadesApp.models import Actividad
        from agenda_colectiva.models import Compromiso
        from rolCRUDApp.models import permiso
        from vecinosApp.models import Vecino

        Actividad.objects.filter(pk=self.propia.pk).update(estado=Actividad.ESTADO_PENDIENTE)
        self.otorgar_actividad('editar_propias', 'asignar_funcionario', 'buscar_vecinos', 'vincular_compromisos_ajenos')
        vecino_centro = Vecino.objects.create(nombre='Vecina Centro', rut='12345678-5', territorio=self.centro)
        vecino_norte = Vecino.objects.create(nombre='Vecina Norte', rut='12345679-3', territorio=self.norte)
        compromiso = Compromiso.objects.create(vecino='Vecina Norte', territorio=self.norte,
                                               fecha_compromiso=timezone.localdate())
        self.rol.permisos.add(permiso.objects.get(codigo='movil.actividades_vision_global'))
        origen = {'alcance': 'delegacion', 'delegacion_id': self.centro.pk}
        destino = {**origen, 'delegacion_destino_id': self.norte.pk}
        formulario = f'/api/actividades/{self.propia.pk}/formulario/'
        vecinos = '/api/actividades/vecinos/'
        compromisos = '/api/actividades/compromisos/'

        anterior = self.client.get(formulario, origen).json()
        self.assertEqual(anterior['valores']['delegacion_id'], self.centro.pk)
        self.assertEqual(self.client.get(vecinos, {**origen, 'actividad_id': self.propia.pk}).json()
                         ['resultados'][0]['id'], vecino_centro.pk)
        for ruta in (formulario, vecinos, compromisos):
            self.assertEqual(self.client.get(ruta, {**destino, 'actividad_id': self.propia.pk}).status_code, 403)

        self.otorgar_actividad('elegir_delegacion')
        respuesta = self.client.get(formulario, {**destino, 'funcionario_id': self.ajena.funcionario_id})
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        datos = respuesta.json()
        self.assertEqual(datos['valores']['delegacion_id'], self.norte.pk)
        self.assertEqual(datos['valores']['funcionario_id'], self.ajena.funcionario_id)
        self.assertEqual(datos['version'], anterior['version'])
        self.assertEqual(self.client.get(vecinos, {**destino, 'actividad_id': self.propia.pk}).json()
                         ['resultados'][0]['id'], vecino_norte.pk)
        self.assertEqual(self.client.get(compromisos, {**destino, 'actividad_id': self.propia.pk}).json()
                         ['resultados'][0]['id'], compromiso.pk)
        self.assertEqual(self.client.get(formulario, {
            'alcance': 'global', 'delegacion_destino_id': self.norte.pk,
        }).status_code, 200)
        self.assertEqual(self.client.get(formulario, {**destino, 'delegacion_id': self.norte.pk}).status_code, 404)
        self.assertEqual(self.client.get(formulario, {**origen, 'delegacion_destino_id': 'inválido'}).status_code, 400)
        self.propia.refresh_from_db()
        self.assertEqual(self.propia.delegacion_id, self.centro.pk)
