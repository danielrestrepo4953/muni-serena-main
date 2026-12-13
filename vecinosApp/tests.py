from io import StringIO

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.template.loader import render_to_string
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from rolCRUDApp.models import UserRole, permiso, rol
from gestion_institucional.models import Delegacion
from sgr_project.validators import _texto_coherente, validar_nombre
from .models import JuntaVecinal, MiembroDirectiva, Vecino

User = get_user_model()


class ValidarNombreTests(SimpleTestCase):
    def test_acepta_nombres_reales(self):
        for nombre in ['Juan Pérez', 'María de la Cruz', 'Yáñez', 'Muñoz', 'Cruz',
                       'Fischer', 'Rosa del Carmen', 'José Ángel', 'Sepúlveda']:
            with self.subTest(nombre=nombre):
                validar_nombre(nombre)

    def test_rechaza_texto_al_azar(self):
        for valor in ['asdf qwer', 'qwrtz', 'asdf', 'qwerty', 'zxcvb', 'qw', 'Fghjkl',
                      'qazwsx', 'xxxx']:
            with self.subTest(valor=valor):
                self.assertFalse(_texto_coherente(valor))

    def test_rechaza_nombres_con_numeros_o_simbolos(self):
        for valor in ['Juan123', 'Ana@', 'Pedro-']:
            with self.subTest(valor=valor):
                with self.assertRaises(ValidationError):
                    validar_nombre(valor)

    def test_rechaza_gibberish_via_validar_nombre(self):
        with self.assertRaises(ValidationError):
            validar_nombre('asdf qwer')


class VecinosListaModalTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='vecuser', email='v@example.org', password='Municipal@2026Segura',
        )
        profile = self.user.security_profile
        profile.correo_verificado = True
        profile.save(update_fields=['correo_verificado'])
        cargo = rol.objects.create(nombre='Gestor vecinos', descripcion='Ve vecinos')
        cargo.permisos.add(*permiso.objects.filter(codigo__in=['vecinos.view', 'vecinos.create', 'vecinos.edit']))
        UserRole.objects.create(user=self.user, rol=cargo)
        self.client.force_login(self.user)

    def test_lista_incluye_botones_de_modal(self):
        respuesta = self.client.get(reverse('vecinos_lista'), secure=True)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'data-modal-url')

    def test_resumen_accesible_por_fila(self):
        for activo, etiqueta in [(True, 'Activo'), (False, 'Inactivo')]:
            with self.subTest(activo=activo):
                fila = render_to_string('vecinosApp/_fila_vecino.html', {
                    'vecino': {'nombre': 'Ana Pérez', 'territorio': {'nombre': 'Centro'}, 'estado': activo},
                })
                self.assertInHTML(
                    '<th scope="row" class="fw-semibold" tabindex="0" '
                    f'aria-label="Ana Pérez, territorio Centro, estado {etiqueta}">Ana Pérez</th>', fila,
                )

    def test_modal_get_vecino_devuelve_formulario(self):
        respuesta = self.client.get(
            reverse('crear_vecino'), secure=True, HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'data-modal-form')


class JuntaVecinalCrudTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Junta', encargado='Ana Junta', direccion='Calle Junta 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.user = User.objects.create_user(
            username='junta_user', email='junta@example.org', password='Municipal@2026Segura',
        )
        profile = self.user.security_profile
        profile.correo_verificado = True
        profile.delegacion = self.delegacion
        profile.save(update_fields=['correo_verificado', 'delegacion'])
        cargo = rol.objects.create(nombre='Gestor juntas', descripcion='Ve juntas')
        cargo.permisos.add(*permiso.objects.filter(codigo__in=[
            'juntas.view', 'juntas.create', 'juntas.edit', 'juntas.delete',
            'vecinos.view', 'vecinos.create', 'vecinos.edit',
        ]))
        UserRole.objects.create(user=self.user, rol=cargo)
        self.client.force_login(self.user)

    def _crear_vecino(self, nombre, rut, territorio=None, junta=None, estado=True):
        return Vecino.objects.create(
            nombre=nombre,
            rut=rut,
            direccion='Calle Vecino 1',
            telefono='+56912345678',
            territorio=territorio or self.delegacion,
            junta_vecinal=junta,
            tipo_gestion='Solicitud',
            estado=estado,
        )

    def test_crear_junta(self):
        respuesta = self.client.post(reverse('crear_junta'), {
            'nombre': 'Junta de Vecinos Los Aromos',
            'numero_personalidad_juridica': 'N° 1234',
            'direccion': 'Calle Los Aromos 100',
            'territorio': self.delegacion.pk,
            'presidente': 'Rosa Vega',
            'telefono': '+56912345678',
            'activa': 'on',
        }, secure=True)
        self.assertEqual(respuesta.status_code, 302)
        junta = JuntaVecinal.objects.get()
        self.assertEqual(junta.territorio, self.delegacion)

    def test_alta_rapida_devuelve_vecino_para_el_formulario_de_junta(self):
        respuesta = self.client.post(reverse('crear_vecino_rapido'), {
            'nombre': 'Rosa Vega',
            'rut': '12.345.678-5',
            'direccion': 'Calle Los Aromos 100',
            'territorio': self.delegacion.pk,
            'telefono': '+56912345678',
            'estado': 'True',
        }, secure=True, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(respuesta.status_code, 200)
        vecino_id = respuesta.json()['vecino']['value']
        respuesta = self.client.post(reverse('crear_junta'), {
            'nombre': 'Junta de Vecinos Los Aromos',
            'direccion': 'Calle Los Aromos 100',
            'territorio': self.delegacion.pk,
            'presidente_vecino': vecino_id,
            'activa': 'on',
        }, secure=True)
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(JuntaVecinal.objects.get().presidente_vecino_id, vecino_id)

    def test_alta_rapida_global_permite_corregir_errores_y_asignar_cualquier_cargo(self):
        self.user.is_superuser = True
        self.user.save(update_fields=['is_superuser'])
        url = reverse('crear_vecino_rapido')

        for cargo, rut in (
            ('presidente_vecino', '12.345.678-5'),
            ('secretario', '12.345.680-7'),
            ('tesorero', '12.345.679-3'),
        ):
            with self.subTest(cargo=cargo):
                anteriores = Vecino.objects.count()
                datos = {
                    'nombre': 'Rosa Vega', 'rut': 'RUT incorrecto',
                    'direccion': '@@@', 'telefono': 'abc', 'estado': 'True',
                }
                for campos, correccion in (
                    ({'territorio', 'rut', 'telefono', 'direccion'}, {'rut': rut}),
                    ({'territorio', 'telefono', 'direccion'}, {'telefono': '941414141'}),
                    ({'territorio', 'direccion'}, {'direccion': 'Dirección de prueba'}),
                    ({'territorio'}, {'territorio': self.delegacion.pk}),
                ):
                    respuesta = self.client.post(url, datos, secure=True, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
                    self.assertEqual(respuesta.status_code, 400)
                    self.assertEqual(set(respuesta.json()['errores']), campos)
                    self.assertIn('Selecciona la delegación', respuesta.json()['mensaje'])
                    self.assertEqual(Vecino.objects.count(), anteriores)
                    datos.update(correccion)

                respuesta = self.client.post(url, datos, secure=True, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
                self.assertEqual(respuesta.status_code, 200)
                self.assertEqual(Vecino.objects.count(), anteriores + 1)
                vecino_id = respuesta.json()['vecino']['value']
                respuesta = self.client.post(reverse('crear_junta'), {
                    'nombre': f'Junta de prueba {cargo.replace("_", " ")}',
                    'direccion': 'Calle Los Aromos 100',
                    'territorio': self.delegacion.pk,
                    cargo: vecino_id,
                    'activa': 'on',
                }, secure=True)
                self.assertEqual(respuesta.status_code, 302)
                self.assertTrue(JuntaVecinal.objects.filter(**{f'{cargo}_id': vecino_id}).exists())

    def test_crear_junta_acepta_nombre_extranjero_complejo(self):
        respuesta = self.client.post(reverse('crear_junta'), {
            'nombre': 'Junta Vecinal Szczecin',
            'territorio': self.delegacion.pk,
            'activa': 'on',
        }, secure=True)

        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(JuntaVecinal.objects.filter(nombre='Junta Vecinal Szczecin').exists())

    def test_crear_directiva_asigna_vecinos_y_admite_multiples_cargos(self):
        presidente = self._crear_vecino('Rosa Vega', '12.345.678-5')
        tesorero = self._crear_vecino('Pedro Soto', '11.111.111-K')

        respuesta = self.client.post(reverse('crear_junta'), {
            'nombre': 'Junta de Vecinos Directiva',
            'territorio': self.delegacion.pk,
            'presidente_vecino': presidente.pk,
            'secretario': presidente.pk,
            'tesorero': tesorero.pk,
            'activa': 'on',
        }, secure=True)

        self.assertEqual(respuesta.status_code, 302)
        junta = JuntaVecinal.objects.get(nombre='Junta de Vecinos Directiva')
        junta.refresh_from_db()
        presidente.refresh_from_db()
        tesorero.refresh_from_db()
        self.assertEqual(junta.presidente_vecino, presidente)
        self.assertEqual(junta.secretario, presidente)
        self.assertEqual(junta.tesorero, tesorero)
        self.assertIsNone(presidente.junta_vecinal)
        self.assertIsNone(tesorero.junta_vecinal)

    def test_directiva_tiene_prioridad_sobre_afiliacion_previa(self):
        junta_existente = JuntaVecinal.objects.create(
            nombre='Junta anterior', territorio=self.delegacion,
        )
        vecino = self._crear_vecino('Rosa Vega', '12.345.678-5', junta=junta_existente)

        respuesta = self.client.post(reverse('crear_junta'), {
            'nombre': 'Junta nueva',
            'territorio': self.delegacion.pk,
            'presidente_vecino': vecino.pk,
            'activa': 'on',
        }, secure=True)

        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(JuntaVecinal.objects.filter(nombre='Junta nueva').exists())
        vecino.refresh_from_db()
        self.assertIsNone(vecino.junta_vecinal)

    def test_rechaza_vecino_de_otra_delegacion(self):
        otra_delegacion = Delegacion.objects.create(
            nombre='Delegación Externa', encargado='Luis Externo', direccion='Calle Externa 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        vecino = self._crear_vecino('Vecino Externo', '11.111.111-K', territorio=otra_delegacion)

        respuesta = self.client.post(reverse('crear_junta'), {
            'nombre': 'Junta de la delegación propia',
            'territorio': self.delegacion.pk,
            'presidente_vecino': vecino.pk,
            'activa': 'on',
        }, secure=True)

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('presidente_vecino', respuesta.context['form'].errors)
        self.assertFalse(JuntaVecinal.objects.filter(nombre='Junta de la delegación propia').exists())

    def test_editar_directiva_conserva_presidente_historico(self):
        junta = JuntaVecinal.objects.create(
            nombre='Junta histórica', territorio=self.delegacion,
            presidente='Presidenta histórica',
        )
        vecino = self._crear_vecino('Presidente actual', '12.345.678-5')

        respuesta = self.client.post(reverse('editar_junta', args=[junta.pk]), {
            'nombre': junta.nombre,
            'territorio': self.delegacion.pk,
            'presidente_vecino': vecino.pk,
            'activa': 'on',
        }, secure=True)

        self.assertEqual(respuesta.status_code, 302)
        junta.refresh_from_db()
        vecino.refresh_from_db()
        self.assertEqual(junta.presidente, 'Presidenta histórica')
        self.assertEqual(junta.presidente_vecino, vecino)
        self.assertIsNone(vecino.junta_vecinal)

    def test_tabla_muestra_cargos_ruts_y_presidente_historico(self):
        junta = JuntaVecinal.objects.create(
            nombre='Junta con directiva', territorio=self.delegacion,
            presidente='Presidenta histórica',
        )
        vecino = self._crear_vecino('Secretaria Actual', '12.345.678-5', junta=junta)
        junta.secretario = vecino
        junta.save(update_fields=['secretario'])

        respuesta = self.client.get(reverse('juntas_lista'), secure=True)

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Presidente/a')
        self.assertContains(respuesta, 'RUT presidente/a')
        self.assertContains(respuesta, 'Secretario/a')
        self.assertContains(respuesta, 'RUT secretario/a')
        self.assertContains(respuesta, 'Tesorero/a')
        self.assertContains(respuesta, 'RUT tesorero/a')
        self.assertContains(respuesta, 'Presidenta histórica')
        self.assertContains(respuesta, '>—</td>', html=False)
        self.assertContains(respuesta, 'Secretaria Actual')
        self.assertContains(respuesta, '12.345.678-5')
        self.assertNotContains(respuesta, 'Vecinos registrados')

    def test_formulario_directiva_usa_selectores_activos_sin_campos_rut(self):
        vecino_activo = self._crear_vecino('Vecino Activo', '12.345.678-5')
        self._crear_vecino('Vecino Inactivo', '11.111.111-K', estado=False)

        respuesta = self.client.get(reverse('crear_junta'), secure=True)

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'name="presidente_vecino"')
        self.assertContains(respuesta, 'name="secretario"')
        self.assertContains(respuesta, 'name="tesorero"')
        self.assertContains(respuesta, 'data-directiva-consulta', count=3)
        self.assertContains(respuesta, 'data-directiva-resultados', count=3)
        self.assertNotContains(respuesta, vecino_activo.nombre)
        self.assertNotContains(respuesta, 'Vecino Inactivo')
        self.assertNotContains(respuesta, 'name="rut"')
        self.assertContains(respuesta, 'vecinosApp/juntas-form.js')
        self.assertContains(respuesta, 'data-vecino-nuevo')
        self.assertContains(respuesta, 'data-vecino-error-campo="telefono"', count=3)
        junta = JuntaVecinal.objects.create(nombre='Junta para editar', territorio=self.delegacion)
        self.assertContains(self.client.get(reverse('editar_junta', args=[junta.pk]), secure=True), 'data-vecino-nuevo')

    def test_sugerencias_globales_solo_devuelven_vecinos_del_territorio_elegido(self):
        otra = Delegacion.objects.create(nombre='Otra delegación', direccion='Calle Dos')
        centro = self._crear_vecino('Rosa Vega', '12.345.678-5')
        externa = self._crear_vecino('Rosa Vega', '12.345.679-3', territorio=otra)
        self._crear_vecino('Rosa Inactiva', '11.111.111-K', estado=False)
        self.user.is_superuser = True
        self.user.save(update_fields=['is_superuser'])
        url = reverse('sugerir_vecinos_directiva')
        for consulta in ('Ros', '12.345.67', '12345678'):
            with self.subTest(consulta=consulta):
                respuesta = self.client.get(url, {'q': consulta, 'territorio': self.delegacion.pk}, secure=True)
                self.assertEqual(respuesta.json()['results'], [
                    {'id': centro.pk, 'nombre': 'Rosa Vega', 'rut': '12.***.***-5'},
                ])
        respuesta = self.client.get(url, {'q': 'Rosa', 'territorio': otra.pk}, secure=True)
        self.assertEqual([fila['id'] for fila in respuesta.json()['results']], [externa.pk])
        self.assertEqual(self.client.get(url, {'q': 'Rosa'}, secure=True).json()['results'], [])

    def test_sugerencias_locales_no_consultan_otra_delegacion(self):
        otra = Delegacion.objects.create(nombre='Otra delegación', direccion='Calle Dos')
        self._crear_vecino('Rosa Externa', '12.345.678-5', territorio=otra)
        respuesta = self.client.get(reverse('sugerir_vecinos_directiva'),
                                     {'q': 'Rosa', 'territorio': otra.pk}, secure=True)
        self.assertEqual(respuesta.json()['results'], [])

    def test_edicion_muestra_asignaciones_sin_precargar_el_padron(self):
        asignados = [
            self._crear_vecino('Rosa Presidenta', '12.345.678-5'),
            self._crear_vecino('Ana Secretaria', '11.111.111-K'),
            self._crear_vecino('Manuel Tesorero', '12.345.679-3'),
        ]
        ajena = self._crear_vecino('Maria Sin Cargo', '12.345.680-7')
        junta = JuntaVecinal.objects.create(
            nombre='Junta para editar', territorio=self.delegacion,
            presidente_vecino=asignados[0], secretario=asignados[1], tesorero=asignados[2],
        )
        respuesta = self.client.get(reverse('editar_junta', args=[junta.pk]), secure=True)
        for vecino in asignados:
            self.assertContains(respuesta, vecino.nombre)
            self.assertNotContains(respuesta, vecino.rut)
        self.assertNotContains(respuesta, ajena.nombre)

    def test_formulario_vecino_no_muestra_campos_de_junta_ni_tipo_gestion(self):
        junta = JuntaVecinal.objects.create(nombre='JJVV Centro', territorio=self.delegacion)
        respuesta = self.client.get(reverse('crear_vecino'), secure=True, HTTP_X_REQUESTED_WITH='XMLHttpRequest')

        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, 'name="junta_vecinal"')
        self.assertNotContains(respuesta, 'name="tipo_gestion"')
        self.assertTrue(JuntaVecinal.objects.filter(pk=junta.pk).exists())

    def test_crear_vecino_usa_valores_predeterminados_de_campos_no_editables(self):
        respuesta = self.client.post(reverse('crear_vecino'), {
            'nombre': 'Pedro Soto',
            'rut': '12.345.678-5',
            'direccion': 'Calle Uno 123',
            'telefono': '+56911112222',
            'territorio': self.delegacion.pk,
            'estado': 'True',
        }, secure=True)
        self.assertEqual(respuesta.status_code, 302)
        vecino = Vecino.objects.get()
        self.assertIsNone(vecino.junta_vecinal)
        self.assertEqual(vecino.tipo_gestion, Vecino.TIPO_SOLICITUD)

    def test_editar_vecino_preserva_valores_de_campos_no_editables(self):
        junta = JuntaVecinal.objects.create(nombre='JJVV Centro', territorio=self.delegacion)
        vecino = self._crear_vecino(
            'Pedro Soto', '12.345.678-5', junta=junta,
        )
        vecino.tipo_gestion = Vecino.TIPO_RECLAMO
        vecino.save(update_fields=['tipo_gestion'])

        formulario = self.client.get(
            reverse('editar_vecino', args=[vecino.pk]), secure=True,
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(formulario.status_code, 200)
        self.assertNotContains(formulario, 'name="junta_vecinal"')
        self.assertNotContains(formulario, 'name="tipo_gestion"')

        respuesta = self.client.post(reverse('editar_vecino', args=[vecino.pk]), {
            'nombre': vecino.nombre,
            'rut': vecino.rut,
            'direccion': vecino.direccion,
            'telefono': vecino.telefono,
            'territorio': self.delegacion.pk,
            'estado': 'True',
        }, secure=True)

        self.assertEqual(respuesta.status_code, 302)
        vecino.refresh_from_db()
        self.assertEqual(vecino.junta_vecinal, junta)
        self.assertEqual(vecino.tipo_gestion, Vecino.TIPO_RECLAMO)

    def test_listado_busca_por_junta_vecinal(self):
        junta = JuntaVecinal.objects.create(
            nombre='Nombre de junta no buscable', territorio=self.delegacion,
        )
        self._crear_vecino(
            'Vecino fuera del término', '12.345.678-5', junta=junta,
        )

        respuesta = self.client.get(reverse('vecinos_lista'), secure=True)

        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, '<th>Junta vecinal</th>', html=False)
        self.assertNotContains(respuesta, 'Tipo de gestión')
        self.assertContains(respuesta, 'Ej. 12.345.678-9, nombre o territorio')

        busqueda = self.client.get(
            reverse('vecinos_lista'), {'q': 'Nombre de junta no buscable'}, secure=True,
        )
        self.assertEqual(busqueda.status_code, 200)
        self.assertEqual(busqueda.context['total'], 1)

    def test_busca_vecino_por_rut_parcial(self):
        vecino = self._crear_vecino('Rosa Parcial', '12.345.678-5')

        for consulta in ('1234', '12345678', '12.345.678', '12.345.678-', '123456785'):
            with self.subTest(consulta=consulta):
                respuesta = self.client.get(reverse('vecinos_lista'), {'q': consulta}, secure=True)
                self.assertEqual(respuesta.status_code, 200)
                self.assertEqual([resultado.pk for resultado in respuesta.context['vecinos']], [vecino.pk])

    def test_endpoint_buscar_vecinos_devuelve_resultados(self):
        vecino = self._crear_vecino('Rosa Endpoint', '11.111.111-K')

        respuesta = self.client.get(
            reverse('buscar_vecinos'), {'q': '11.111'}, secure=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()['results'][0]['id'], vecino.pk)

    def test_crear_vecino_ajax_responde_fila_sin_redireccion(self):
        respuesta = self.client.post(reverse('crear_vecino'), {
            'nombre': 'Nuevo Modal',
            'rut': '12.345.678-5',
            'direccion': 'Calle Nueva 123',
            'telefono': '+56911112222',
            'territorio': self.delegacion.pk,
            'estado': 'True',
        }, secure=True, HTTP_X_REQUESTED_WITH='XMLHttpRequest')

        self.assertEqual(respuesta.status_code, 200)
        datos = respuesta.json()
        self.assertTrue(datos['ok'])
        self.assertIn('html', datos)
        self.assertNotIn('redirect', datos)
        self.assertEqual(datos['accion'], 'insertar')

    def test_eliminar_junta(self):
        junta = JuntaVecinal.objects.create(nombre='JJVV Norte', territorio=self.delegacion)
        respuesta = self.client.post(reverse('eliminar_junta', args=[junta.pk]), secure=True)
        self.assertEqual(respuesta.status_code, 302)
        self.assertFalse(JuntaVecinal.objects.filter(pk=junta.pk).exists())


class VecinoAfiliacionJuntaTests(TestCase):
    def setUp(self):
        self.territorio = Delegacion.objects.create(
            nombre='Delegación Afiliación', encargado='Ana Afiliación',
            direccion='Calle Afiliación 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.otro_territorio = Delegacion.objects.create(
            nombre='Delegación Externa Afiliación', encargado='Luis Afiliación',
            direccion='Calle Afiliación 2', tipo=Delegacion.TIPO_URBANA,
        )
        self.junta = JuntaVecinal.objects.create(
            nombre='Junta del territorio', territorio=self.territorio,
        )
        self.otra_junta = JuntaVecinal.objects.create(
            nombre='Junta del otro territorio', territorio=self.otro_territorio,
        )
        self.vecino = Vecino.objects.create(
            nombre='Juan Pérez', rut='12345678-5', direccion='Calle Uno',
            telefono='+56912345678', territorio=self.territorio,
            junta_vecinal=self.junta,
        )

    def _datos(self, **extra):
        datos = {
            'nombre': self.vecino.nombre,
            'rut': self.vecino.rut,
            'direccion': self.vecino.direccion,
            'telefono': self.vecino.telefono,
            'territorio': self.territorio.pk,
            'estado': 'True',
        }
        datos.update(extra)
        return datos

    def test_formulario_omite_campos_y_edicion_preserva_afiliacion_existente(self):
        from .forms import VecinoForm

        form = VecinoForm(data=self._datos(), instance=self.vecino)

        self.assertTrue(form.is_valid(), form.errors)
        self.assertNotIn('junta_vecinal', form.fields)
        self.assertNotIn('tipo_gestion', form.fields)
        form.save()
        self.vecino.refresh_from_db()
        self.assertEqual(self.vecino.junta_vecinal, self.junta)
        self.assertEqual(self.vecino.tipo_gestion, Vecino.TIPO_SOLICITUD)

    def test_post_no_modifica_campos_retirados_del_formulario(self):
        from .forms import VecinoForm

        form = VecinoForm(
            data=self._datos(
                junta_vecinal=self.otra_junta.pk,
                tipo_gestion=Vecino.TIPO_RECLAMO,
            ),
            instance=self.vecino,
        )

        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.vecino.refresh_from_db()
        self.assertEqual(self.vecino.junta_vecinal, self.junta)
        self.assertEqual(self.vecino.tipo_gestion, Vecino.TIPO_SOLICITUD)

    def test_vecino_con_cargo_no_puede_editar_afiliacion_y_se_limpia(self):
        from .forms import VecinoForm

        JuntaVecinal.objects.create(
            nombre='Junta presidida', territorio=self.territorio,
            presidente_vecino=self.vecino,
        )
        form = VecinoForm(
            data=self._datos(),
            instance=self.vecino,
        )

        self.assertNotIn('junta_vecinal', form.fields)
        self.assertNotIn('tipo_gestion', form.fields)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.vecino.refresh_from_db()
        self.assertIsNone(self.vecino.junta_vecinal)


class SmokeModalesTests(TestCase):
    """Renderiza todos los listados y formularios en modal para detectar errores de plantilla."""

    LISTADOS = [
        'inicio', 'ficha_personal_lista', 'tubo_tablero', 'lista_casos',
        'dashboard_evidencias', 'periodos_lista', 'inicio_rolCRUD', 'tipos_lista',
        'vecinos_lista', 'juntas_lista', 'usuarios_lista', 'cuentas_lista',
        'resumen_colectivo', 'actividades_lista', 'actividades_servicios_lista',
        'reportes', 'resumen_general', 'calificaciones_lista',
    ]
    FORMULARIOS = [
        'crear_delegacion', 'crear_vecino', 'crear_junta', 'crear_tipo', 'crear_periodo', 'crearrol',
        'crear_cuenta', 'subir_evidencia', 'crear_caso',
        'crear_actividad_servicio', 'crear_calificacion',
    ]

    def setUp(self):
        self.admin = User.objects.create_superuser(
            username='admin_smoke', email='admin_smoke@example.org', password='Municipal@2026Segura',
        )
        profile = self.admin.security_profile
        profile.correo_verificado = True
        profile.save(update_fields=['correo_verificado'])
        self.client.force_login(self.admin)

    def test_listados_renderizan(self):
        for nombre in self.LISTADOS:
            with self.subTest(url=nombre):
                respuesta = self.client.get(reverse(nombre), secure=True)
                self.assertEqual(respuesta.status_code, 200)

    def test_formularios_en_modal_renderizan(self):
        for nombre in self.FORMULARIOS:
            with self.subTest(url=nombre):
                respuesta = self.client.get(
                    reverse(nombre), secure=True, HTTP_X_REQUESTED_WITH='XMLHttpRequest',
                )
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, 'data-modal-form', status_code=200)


class MiembroDirectivaTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Directiva', encargado='Ana Directiva',
            direccion='Calle 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.junta_uno = JuntaVecinal.objects.create(
            nombre='Junta Uno', direccion='Calle 2', territorio=self.delegacion,
        )
        self.junta_dos = JuntaVecinal.objects.create(
            nombre='Junta Dos', direccion='Calle 3', territorio=self.delegacion,
        )
        self.vecino = Vecino.objects.create(
            nombre='Juan Pérez', rut='12345678-5', direccion='Calle 4',
            telefono='+56912345678', territorio=self.delegacion,
        )
        self.vecino_dos = Vecino.objects.create(
            nombre='María Soto', rut='11111111-1', direccion='Calle 5',
            telefono='+56911111111', territorio=self.delegacion,
        )

    def test_no_permite_el_mismo_cargo_en_dos_organizaciones(self):
        MiembroDirectiva.objects.create(
            junta=self.junta_uno, vecino=self.vecino, cargo='Presidente',
        )
        with self.assertRaises(ValidationError):
            MiembroDirectiva(
                junta=self.junta_dos, vecino=self.vecino, cargo='Presidente',
            ).full_clean()

    def test_permite_dos_cargos_distintos_en_la_misma_organizacion(self):
        MiembroDirectiva.objects.create(
            junta=self.junta_uno, vecino=self.vecino, cargo='Presidente',
        )
        segundo = MiembroDirectiva(
            junta=self.junta_uno, vecino=self.vecino, cargo='Secretario',
        )
        segundo.full_clean()

    def test_formulario_sincroniza_la_directiva(self):
        from .forms import JuntaVecinalForm

        form = JuntaVecinalForm(data={
            'nombre': 'Junta Formulario',
            'direccion': 'Calle 6',
            'territorio': self.delegacion.pk,
            'presidente_vecino': self.vecino.pk,
            'secretario': self.vecino_dos.pk,
            'activa': True,
        })
        self.assertTrue(form.is_valid(), form.errors)
        junta = form.save()
        self.assertTrue(MiembroDirectiva.objects.filter(
            junta=junta, vecino=self.vecino, cargo='Presidente', activo=True,
        ).exists())
        self.assertTrue(MiembroDirectiva.objects.filter(
            junta=junta, vecino=self.vecino_dos, cargo='Secretario', activo=True,
        ).exists())

    def test_al_retirar_el_ultimo_cargo_no_se_restablece_afiliacion(self):
        from .forms import JuntaVecinalForm

        self.junta_uno.presidente_vecino = self.vecino
        self.junta_uno.save(update_fields=['presidente_vecino'])
        self.vecino.junta_vecinal = self.junta_uno
        self.vecino.save(update_fields=['junta_vecinal'])
        form = JuntaVecinalForm(
            data={
                'nombre': self.junta_uno.nombre,
                'territorio': self.delegacion.pk,
                'presidente_vecino': '',
                'secretario': '',
                'tesorero': '',
                'activa': 'on',
            },
            instance=self.junta_uno,
        )

        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.vecino.refresh_from_db()
        self.assertIsNone(self.vecino.junta_vecinal)
        self.assertFalse(MiembroDirectiva.objects.filter(
            junta=self.junta_uno, vecino=self.vecino, cargo='Presidente', activo=True,
        ).exists())


class ConciliarDirectivasTests(TestCase):
    def setUp(self):
        self.territorio = Delegacion.objects.create(
            nombre='Delegación Conciliación', encargado='Ana Conciliación',
            direccion='Calle Conciliación 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.junta = JuntaVecinal.objects.create(
            nombre='Junta Conciliación', territorio=self.territorio,
        )
        self.vecino_oficial = Vecino.objects.create(
            nombre='Juan Pérez', rut='12345678-5', direccion='Calle Uno',
            telefono='+56912345678', territorio=self.territorio,
            junta_vecinal=self.junta,
        )
        self.vecino_espejo = Vecino.objects.create(
            nombre='María Soto', rut='11111111-1', direccion='Calle Dos',
            telefono='+56911111111', territorio=self.territorio,
        )
        self.junta.presidente_vecino = self.vecino_oficial
        self.junta.save(update_fields=['presidente_vecino'])
        self.miembro = MiembroDirectiva.objects.create(
            junta=self.junta, vecino=self.vecino_espejo,
            cargo=MiembroDirectiva.PRESIDENTE, activo=True,
        )
        self.director = MiembroDirectiva.objects.create(
            junta=self.junta, vecino=self.vecino_espejo,
            cargo=MiembroDirectiva.DIRECTOR, activo=True,
        )

    def test_dry_run_no_modifica_y_apply_concilia_idempotentemente(self):
        salida = StringIO()
        call_command('conciliar_directivas', stdout=salida)

        self.miembro.refresh_from_db()
        self.vecino_oficial.refresh_from_db()
        self.assertEqual(self.miembro.vecino, self.vecino_espejo)
        self.assertEqual(self.vecino_oficial.junta_vecinal, self.junta)
        self.assertIn('Vista previa solamente', salida.getvalue())

        call_command('conciliar_directivas', '--apply', stdout=StringIO())
        self.miembro.refresh_from_db()
        self.vecino_oficial.refresh_from_db()
        self.assertEqual(self.miembro.vecino, self.vecino_oficial)
        self.assertTrue(self.miembro.activo)
        self.director.refresh_from_db()
        self.assertTrue(self.director.activo)
        self.assertIsNone(self.vecino_oficial.junta_vecinal)

        salida = StringIO()
        call_command('conciliar_directivas', stdout=salida)
        self.assertIn('Cargos a revisar: 0; afiliaciones de vecino a limpiar: 0.', salida.getvalue())

    def test_apply_se_detiene_ante_cargo_oficial_duplicado(self):
        otra_junta = JuntaVecinal.objects.create(
            nombre='Otra junta', territorio=self.territorio,
            presidente_vecino=self.vecino_oficial,
        )

        with self.assertRaises(CommandError):
            call_command('conciliar_directivas', '--apply', stdout=StringIO(), stderr=StringIO())

        self.assertTrue(JuntaVecinal.objects.filter(pk=otra_junta.pk).exists())
        self.miembro.refresh_from_db()
        self.assertEqual(self.miembro.vecino, self.vecino_espejo)

    def test_url_directa_de_crear_vecino_redirige_al_modal_de_la_lista(self):
        admin = User.objects.create_superuser(
            username='modalurl', email='modalurl@example.org',
            password='Municipal@2026Segura',
        )
        admin.security_profile.correo_verificado = True
        admin.security_profile.save(update_fields=['correo_verificado'])
        self.client.force_login(admin)
        respuesta = self.client.get(reverse('crear_vecino'), secure=True)
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn('/vecinos/', respuesta['Location'])
        self.assertIn('abrir_modal=', respuesta['Location'])


class PermisoTerritorialVecinosTests(TestCase):
    def setUp(self):
        self.principal = Delegacion.objects.create(nombre='Centro')
        self.otra = Delegacion.objects.create(nombre='Norte')
        self.usuario = User.objects.create_user(username='gestor-territorial')
        perfil = self.usuario.security_profile
        perfil.correo_verificado = True
        perfil.delegacion = self.principal
        perfil.save()
        self.rol = rol.objects.create(nombre='Administrador de prueba', tipo_rol='admin')
        self.rol.permisos.add(*permiso.objects.filter(codigo__in=(
            'acceso.vision_global', 'vecinos.create', 'vecinos.edit',
        )))
        UserRole.objects.create(user=self.usuario, rol=self.rol)
        self.client.force_login(self.usuario)
        sesion = self.client.session
        sesion['delegacion_activa_id'] = self.otra.pk
        sesion.save()
        self.ajax = {'secure': True, 'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        self.datos = {
            'nombre': 'Rosa Vega', 'rut': '12345678-5', 'direccion': 'Calle Central 150',
            'telefono': '912345678', 'estado': 'True',
        }

    def test_vision_global_solo_presenta_la_principal_al_crear(self):
        respuesta = self.client.get(reverse('crear_vecino'), **self.ajax)
        campo = respuesta.context['form'].fields['territorio']
        self.assertEqual(list(campo.queryset), [self.principal])
        self.assertEqual(campo.initial, self.principal)

    def test_altas_rechazan_otra_delegacion_y_aceptan_la_principal(self):
        for nombre in ('crear_vecino', 'crear_vecino_rapido'):
            with self.subTest(ruta=nombre):
                ruta = reverse(nombre)
                self.client.post(ruta, {**self.datos, 'territorio': self.otra.pk}, **self.ajax)
                self.assertFalse(Vecino.objects.exists())
        self.client.post(reverse('crear_vecino_rapido'), self.datos, **self.ajax)
        self.assertEqual(Vecino.objects.get().territorio, self.principal)

    def test_edicion_conserva_territorio_existente(self):
        vecino = Vecino.objects.create(
            nombre='Rosa Vega', rut=self.datos['rut'], direccion='Calle Central 100',
            telefono='912345678', territorio=self.otra,
        )
        ruta = reverse('editar_vecino', args=[vecino.pk])
        self.client.post(ruta, {**self.datos, 'territorio': self.principal.pk}, **self.ajax)
        vecino.refresh_from_db()
        self.assertEqual(vecino.direccion, 'Calle Central 100')
        self.client.post(ruta, {**self.datos, 'territorio': self.otra.pk}, **self.ajax)
        vecino.refresh_from_db()
        self.assertEqual(vecino.territorio, self.otra)
        self.assertEqual(vecino.direccion, self.datos['direccion'])

    def test_permiso_explicito_permite_crear_en_otra_delegacion(self):
        self.rol.permisos.add(permiso.objects.get(codigo='acceso.elegir_delegacion_vecinos'))
        self.client.post(reverse('crear_vecino'), {**self.datos, 'territorio': self.otra.pk}, **self.ajax)
        self.assertEqual(Vecino.objects.get().territorio, self.otra)
