import tempfile
from datetime import date

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from agenda_colectiva.models import Compromiso
from catalogosApp.models import SubAtencion, TipoAtencion
from evidenciasApp.models import Evidencia
from gestion_institucional.models import Delegacion
from rolCRUDApp.models import UserRole, permiso, rol
from vecinosApp.models import JuntaVecinal, MiembroDirectiva, Vecino
from .forms import CasoSocialForm
from .models import AtencionCaso, CasoSocial
from vecinosApp.models import Vecino

User = get_user_model()

PNG = (
    b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
    b'\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01'
    b'\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82'
)


class CasosSocialesListaTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Casos',
            encargado='Juan Pérez',
            direccion='Av. Casos 123',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.user = User.objects.create_user(
            username='casosuser', email='casos@example.org', password='Municipal@2026Segura',
        )
        profile = self.user.security_profile
        profile.correo_verificado = True
        profile.delegacion = self.delegacion
        profile.save(update_fields=['correo_verificado', 'delegacion'])
        cargo = rol.objects.create(nombre='Gestor social', descripcion='Ve casos sociales')
        cargo.permisos.add(*permiso.objects.filter(codigo='social.view'))
        UserRole.objects.create(user=self.user, rol=cargo)
        self.client.force_login(self.user)

    def _crear_casos(self, cantidad):
        for i in range(cantidad):
            CasoSocial.objects.create(
                rut_vecino=f'900000{i}-1',
                nombre_vecino=f'Beneficiario {i:03d}',
                direccion=f'Calle {i} La Serena',
                telefono=f'+5690000{i:04d}',
                delegacion=self.delegacion,
            )

    def test_lista_pagina_de_a_diez(self):
        self._crear_casos(15)
        respuesta = self.client.get(reverse('lista_casos'))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(respuesta.context['casos']), 10)
        self.assertEqual(respuesta.context['total'], 15)

    def test_per_page_configurable(self):
        self._crear_casos(15)
        respuesta = self.client.get(reverse('lista_casos'), {'per_page': '25'})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(respuesta.context['casos']), 15)

    def test_lista_carga_version_actualizada_del_selector_de_beneficiario(self):
        respuesta = self.client.get(reverse('lista_casos'))

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(
            respuesta,
            'atencion_social/beneficiario-autocomplete.js?v=20261125-alta-vecino',
        )

    def test_busca_por_nombre(self):
        self._crear_casos(5)
        respuesta = self.client.get(reverse('lista_casos'), {'q': 'Beneficiario 002'})
        casos = list(respuesta.context['casos'])
        self.assertEqual(len(casos), 1)
        self.assertEqual(casos[0].nombre_vecino, 'Beneficiario 002')

    def test_busca_por_rut_exacto(self):
        self._crear_casos(5)
        respuesta = self.client.get(reverse('lista_casos'), {'q': '9000003-1'})
        casos = list(respuesta.context['casos'])
        self.assertEqual(len(casos), 1)
        self.assertEqual(casos[0].rut_vecino, '9000003-1')

    def test_busca_por_rut_parcial(self):
        self._crear_casos(5)
        respuesta = self.client.get(reverse('lista_casos'), {'q': '9000003'})
        casos = list(respuesta.context['casos'])
        self.assertEqual(len(casos), 1)
        self.assertEqual(casos[0].rut_vecino, '9000003-1')

    def test_busqueda_sin_resultados(self):
        self._crear_casos(5)
        respuesta = self.client.get(reverse('lista_casos'), {'q': 'zzzzzz'})
        self.assertEqual(respuesta.context['total'], 0)
        self.assertEqual(list(respuesta.context['casos']), [])


class CasosAislamientoDelegacionTests(TestCase):
    def setUp(self):
        self.delegacion_a = Delegacion.objects.create(
            nombre='Delegación A', encargado='Ana A', direccion='Calle A 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.delegacion_b = Delegacion.objects.create(
            nombre='Delegación B', encargado='Beto B', direccion='Calle B 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.user = User.objects.create_user(
            username='sociala', email='sociala@example.org', password='Municipal@2026Segura',
        )
        profile = self.user.security_profile
        profile.correo_verificado = True
        profile.delegacion = self.delegacion_a
        profile.save(update_fields=['correo_verificado', 'delegacion'])
        cargo = rol.objects.create(nombre='Social A', descripcion='Casos A')
        cargo.permisos.add(*permiso.objects.filter(codigo__in=['social.view', 'movil.social']))
        UserRole.objects.create(user=self.user, rol=cargo)
        self.client.force_login(self.user)

        self.caso_a = CasoSocial.objects.create(
            rut_vecino='11111111-1', nombre_vecino='Caso Delegación A',
            direccion='Calle A', telefono='+56911111111', delegacion=self.delegacion_a,
        )
        self.caso_b = CasoSocial.objects.create(
            rut_vecino='22222222-2', nombre_vecino='Caso Delegación B',
            direccion='Calle B', telefono='+56922222222', delegacion=self.delegacion_b,
        )

    def test_lista_solo_la_propia_delegacion(self):
        respuesta = self.client.get(reverse('lista_casos'))
        casos = list(respuesta.context['casos'])
        self.assertEqual([c.pk for c in casos], [self.caso_a.pk])

    def test_no_puede_ver_detalle_de_otra_delegacion(self):
        self.assertEqual(self.client.get(reverse('detalle_caso', args=[self.caso_a.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('detalle_caso', args=[self.caso_b.pk])).status_code, 404)

    def test_api_lista_y_detalle_respetan_la_delegacion(self):
        AtencionCaso.objects.create(
            caso=self.caso_a,
            etapa=1,
            fecha=date(2026, 11, 3),
            servicio='Apoyo social',
            observacion='Seguimiento inicial',
            resultado=AtencionCaso.RESULTADO_PENDIENTE,
        )

        respuesta = self.client.get('/api/social/casos/')

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual([caso['id'] for caso in respuesta.json()['cases']], [self.caso_a.pk])
        detalle = self.client.get(f'/api/social/casos/{self.caso_a.pk}/')
        self.assertEqual(detalle.status_code, 200)
        self.assertEqual(detalle.json()['case']['attentions'][0]['service'], 'Apoyo social')
        self.assertEqual(self.client.get(f'/api/social/casos/{self.caso_b.pk}/').status_code, 404)

    def test_api_social_requiere_permiso_de_visualizacion(self):
        otro = User.objects.create_user(
            username='sinpermiso', email='sinpermiso@example.org', password='Municipal@2026Segura',
        )
        otro.security_profile.correo_verificado = True
        otro.security_profile.delegacion = self.delegacion_a
        otro.security_profile.save(update_fields=['correo_verificado', 'delegacion'])
        self.client.force_login(otro)

        respuesta = self.client.get('/api/social/casos/')

        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(respuesta.json(), {'ok': False, 'error': 'permission_denied'})


class AsociarVecinoCasoHistoricoTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Histórica', encargado='Ana Histórica',
            direccion='Calle Histórica 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.user = User.objects.create_superuser(
            username='admin_historico', email='admin_historico@example.org',
            password='Municipal@2026Segura',
        )
        self.user.security_profile.correo_verificado = True
        self.user.security_profile.save(update_fields=['correo_verificado'])
        cargo = rol.objects.create(nombre='Editor social histórico', descripcion='Edita casos históricos')
        cargo.permisos.add(*permiso.objects.filter(codigo='social.edit'))
        UserRole.objects.create(user=self.user, rol=cargo)
        self.client.force_login(self.user)
        session = self.client.session
        session['delegacion_activa_id'] = self.delegacion.pk
        session.save()

        self.vecino = Vecino.objects.create(
            nombre='Vecina Histórica', rut='12.345.678-5', direccion='Calle Vecina 5',
            telefono='+56912345678', territorio=self.delegacion, estado=True,
        )
        self.caso = CasoSocial.objects.create(
            rut_vecino='12.345.678-5', nombre_vecino='Datos históricos',
            direccion='Dirección histórica', telefono='+56900000000', delegacion=None,
        )

    def test_asocia_vecino_activo_a_caso_sin_delegacion(self):
        respuesta = self.client.post(reverse('editar_caso', args=[self.caso.pk]), {
            'vecino': self.vecino.pk,
            'rut_vecino': self.vecino.rut,
            'nombre_vecino': self.vecino.nombre,
            'direccion': self.vecino.direccion,
            'telefono': self.vecino.telefono,
        })

        self.assertEqual(respuesta.status_code, 302)
        self.caso.refresh_from_db()
        self.assertEqual(self.caso.vecino, self.vecino)
        self.assertEqual(self.caso.delegacion, self.delegacion)


class AutocompletadoBeneficiarioTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Autocompletado', encargado='Ana Autocompletado',
            direccion='Calle Autocompletado 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.otra_delegacion = Delegacion.objects.create(
            nombre='Delegación Vecina', encargado='Beto Vecino',
            direccion='Calle Vecina 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.user = User.objects.create_user(
            username='social_autocomplete', email='social_autocomplete@example.org',
            password='Municipal@2026Segura',
        )
        profile = self.user.security_profile
        profile.correo_verificado = True
        profile.delegacion = self.delegacion
        profile.save(update_fields=['correo_verificado', 'delegacion'])
        self.cargo = rol.objects.create(nombre='Consulta social', descripcion='Consulta beneficiarios')
        self.cargo.permisos.add(*permiso.objects.filter(codigo__in=[
            'social.view', 'social.create', 'social.edit', 'vecinos.create',
        ]))
        UserRole.objects.create(user=self.user, rol=self.cargo)
        self.client.force_login(self.user)

        self.vecino = Vecino.objects.create(
            nombre='Vecina Autocompletado', rut='12.345.678-5',
            direccion='Calle Actual 5', telefono='+56912345678',
            territorio=self.delegacion, estado=True,
        )
        Vecino.objects.create(
            nombre='Vecino Inactivo', rut='12.345.679-3',
            direccion='Calle Inactiva 1', telefono='+56900000001',
            territorio=self.delegacion, estado=False,
        )
        self.vecino_otra_delegacion = Vecino.objects.create(
            nombre='Vecino Otra Delegación', rut='12.345.680-0',
            direccion='Calle Externa 1', telefono='+56900000002',
            territorio=self.otra_delegacion, estado=True,
        )

    def test_sugerencias_filtran_por_delegacion_estado_y_enmascaran_rut(self):
        respuesta = self.client.get(reverse('sugerencias_vecinos_beneficiario'), {'q': '12.3'})

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()['results'], [{
            'id': self.vecino.pk,
            'nombre': self.vecino.nombre,
            'rut': '••••••••5',
        }])

    def test_sugerencias_aceptan_cuerpo_completo_y_digito_verificador(self):
        for consulta in ('12345678', '12.345.678', '12.345.678-', '123456785'):
            with self.subTest(consulta=consulta):
                respuesta = self.client.get(reverse('sugerencias_vecinos_beneficiario'), {'q': consulta})
                self.assertEqual([vecino['id'] for vecino in respuesta.json()['results']], [self.vecino.pk])

    def test_sugerencias_requieren_tres_caracteres(self):
        respuesta = self.client.get(reverse('sugerencias_vecinos_beneficiario'), {'q': '12'})

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), {'results': []})

    def test_sugerencias_estan_limitadas_a_diez_resultados(self):
        for indice in range(11):
            Vecino.objects.create(
                nombre=f'Vecino Coincidente {indice}', rut=f'9876543{indice}-1',
                direccion='Calle Coincidente 1', telefono='+56912345678',
                territorio=self.delegacion, estado=True,
            )

        respuesta = self.client.get(reverse('sugerencias_vecinos_beneficiario'), {'q': '987'})

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(respuesta.json()['results']), 10)

    def test_detalle_devuelve_datos_solo_dentro_de_la_delegacion(self):
        propia = self.client.get(reverse('detalle_vecino_sugerido', args=[self.vecino.pk]))
        externa = self.client.get(
            reverse('detalle_vecino_sugerido', args=[self.vecino_otra_delegacion.pk]),
        )

        self.assertEqual(propia.status_code, 200)
        self.assertEqual(propia.json()['rut'], self.vecino.rut)
        self.assertEqual(externa.status_code, 404)

    def test_modal_ofrece_registrar_vecino_en_el_mismo_formulario(self):
        respuesta = self.client.get(
            reverse('crear_caso'), HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Registrar nuevo vecino')
        self.assertContains(respuesta, f'data-alta-vecino-url="{reverse("crear_vecino_para_nuevo_caso")}"')
        self.assertNotContains(respuesta, 'target="_blank"')

    def _datos_alta(self):
        return {
            'rut': '12.345.680-7', 'nombre': 'Rosa Vega',
            'direccion': 'Calle Los Aromos 100', 'telefono': '941414141',
        }

    def _caso_con_vecino(self, vecino):
        return CasoSocial.objects.create(
            vecino=vecino, delegacion=vecino.territorio, rut_vecino=vecino.rut,
            nombre_vecino=vecino.nombre, direccion=vecino.direccion, telefono=vecino.telefono,
        )

    def test_alta_usa_la_delegacion_activa_y_devuelve_datos_tras_corregir(self):
        url = reverse('crear_vecino_para_nuevo_caso')
        datos = {**self._datos_alta(), 'territorio': self.otra_delegacion.pk, 'estado': 'False'}
        respuesta = self.client.post(url, {**datos, 'telefono': 'abc'})
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('telefono', respuesta.json()['errores'])
        self.assertFalse(Vecino.objects.filter(nombre=datos['nombre']).exists())

        respuesta = self.client.post(url, datos)
        self.assertEqual(respuesta.status_code, 201)
        vecino = Vecino.objects.get(pk=respuesta.json()['vecino']['id'])
        self.assertEqual(vecino.territorio, self.delegacion)
        self.assertTrue(vecino.estado)
        self.assertEqual(respuesta.json()['vecino'], {
            'id': vecino.pk, 'rut': datos['rut'], 'nombre': datos['nombre'],
            'direccion': datos['direccion'], 'telefono': datos['telefono'],
        })
        self.assertFalse(CasoSocial.objects.exists())

    def test_edicion_crea_vecino_en_delegacion_del_caso_y_reemplaza_al_guardar(self):
        self.user.is_superuser = True
        self.user.save(update_fields=['is_superuser'])
        caso = self._caso_con_vecino(self.vecino_otra_delegacion)
        editar = reverse('editar_caso', args=[caso.pk])
        alta = reverse('crear_vecino_para_caso', args=[caso.pk])
        for cabeceras in ({}, {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}):
            respuesta = self.client.get(editar, **cabeceras)
            self.assertContains(respuesta, f'data-alta-vecino-url="{alta}"')

        respuesta = self.client.post(alta, self._datos_alta())
        self.assertEqual(respuesta.status_code, 201)
        datos = respuesta.json()['vecino']
        vecino = Vecino.objects.get(pk=datos['id'])
        self.assertEqual(vecino.territorio, self.otra_delegacion)
        caso.refresh_from_db()
        self.assertEqual(caso.vecino, self.vecino_otra_delegacion)

        respuesta = self.client.post(editar, {
            'vecino': datos['id'], 'rut_vecino': datos['rut'], 'nombre_vecino': datos['nombre'],
            'direccion': datos['direccion'], 'telefono': datos['telefono'],
        })
        self.assertEqual(respuesta.status_code, 302)
        caso.refresh_from_db()
        self.assertEqual(caso.vecino, vecino)
        self.assertEqual(caso.rut_vecino, vecino.rut)
        self.assertEqual(caso.nombre_vecino, vecino.nombre)
        self.assertEqual(caso.direccion, vecino.direccion)
        self.assertEqual(caso.telefono, vecino.telefono)

    def test_alta_para_edicion_respeta_permisos_y_alcance_del_caso(self):
        caso_externo = self._caso_con_vecino(self.vecino_otra_delegacion)
        url_externa = reverse('crear_vecino_para_caso', args=[caso_externo.pk])
        self.assertEqual(self.client.post(url_externa, self._datos_alta()).status_code, 404)
        caso = self._caso_con_vecino(self.vecino)
        url = reverse('crear_vecino_para_caso', args=[caso.pk])
        self.cargo.permisos.remove(permiso.objects.get(codigo='social.edit'))
        self.assertEqual(self.client.post(url, self._datos_alta()).status_code, 403)
        self.cargo.permisos.remove(permiso.objects.get(codigo='vecinos.create'))
        self.assertEqual(
            self.client.post(reverse('crear_vecino_para_nuevo_caso'), self._datos_alta()).status_code, 403,
        )

    def test_cambio_de_vecino_sincroniza_todos_sus_casos(self):
        casos = [
            CasoSocial.objects.create(
                vecino=self.vecino,
                rut_vecino=self.vecino.rut,
                nombre_vecino=self.vecino.nombre,
                direccion=self.vecino.direccion,
                telefono=self.vecino.telefono,
                delegacion=self.delegacion,
            )
            for _ in range(2)
        ]
        self.vecino.rut = '13.456.789-0'
        self.vecino.nombre = 'Vecina Actualizada'
        self.vecino.direccion = 'Calle Nueva 8'
        self.vecino.telefono = '+56987654321'
        self.vecino.save()

        for caso in casos:
            caso.refresh_from_db()
            self.assertEqual(caso.rut_vecino, self.vecino.rut)
            self.assertEqual(caso.nombre_vecino, self.vecino.nombre)
            self.assertEqual(caso.direccion, self.vecino.direccion)
            self.assertEqual(caso.telefono, self.vecino.telefono)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class GestionSocialConTuboYEvidenciaTests(TestCase):
    """RF-016 / punto 50: tipo, subtipo, visita, tubo de trabajo y evidencia adjunta."""

    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Tubo', encargado='Ana Tubo', direccion='Calle Tubo 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.user = User.objects.create_user(
            username='tubouser', email='tubo@example.org', password='Municipal@2026Segura',
        )
        profile = self.user.security_profile
        profile.correo_verificado = True
        profile.delegacion = self.delegacion
        profile.save(update_fields=['correo_verificado', 'delegacion'])
        cargo = rol.objects.create(nombre='Gestor tubo', descripcion='Gestiona casos sociales')
        cargo.permisos.add(*permiso.objects.filter(codigo__in=[
            'social.view', 'social.edit', 'agenda.view', 'agenda.create',
        ]))
        UserRole.objects.create(user=self.user, rol=cargo)
        self.client.force_login(self.user)

        self.tipo = TipoAtencion.objects.create(nombre='Ayuda social')
        self.subtipo = SubAtencion.objects.create(nombre='Canasta familiar', tipo_atencion=self.tipo)
        self.otro_tipo = TipoAtencion.objects.create(nombre='Salud dental')
        self.otro_subtipo = SubAtencion.objects.create(nombre='Hora dental', tipo_atencion=self.otro_tipo)
        self.vecino = Vecino.objects.create(
            nombre='Vecina Tubo', rut='12345678-5',
            direccion='Calle Uno 100', telefono='+56911112222',
            territorio=self.delegacion,
        )
        self.junta = JuntaVecinal.objects.create(
            nombre='Junta Tubo', territorio=self.delegacion,
            presidente_vecino=self.vecino,
        )

        self.caso = CasoSocial.objects.create(
            rut_vecino='12345678-5', nombre_vecino='Vecina Tubo',
            direccion='Calle Uno 100', telefono='+56911112222', delegacion=self.delegacion,
        )

    def _post(self, **extra):
        datos = {
            'servicio': 'Canasta de alimentos',
            'tipo_atencion': self.tipo.pk,
            'subtipo_atencion': self.subtipo.pk,
            'observacion': 'Se entrega ayuda',
            'resultado': 'Pendiente',
        }
        datos.update(extra)
        return self.client.post(reverse('agregar_atencion', args=[self.caso.pk]), datos)

    def _publicar_compromiso(self, **origen):
        from datetime import timedelta
        from django.utils import timezone

        return self.client.post(reverse('crear_compromiso'), {
            'descripcion': 'Entregar canasta de alimentos al vecino',
            'fecha_compromiso': (timezone.localdate() + timedelta(days=5)).isoformat(),
            'responsable': self.user.pk,
            **origen,
        })

    def _editar(self, etapa, **extra):
        return self.client.post(reverse('editar_etapa_social', args=[self.caso.pk, etapa.pk]), {
            'servicio': 'Entrega actualizada',
            'tipo_atencion': self.tipo.pk,
            'observacion': 'Seguimiento registrado',
            'resultado': AtencionCaso.RESULTADO_PENDIENTE,
            **extra,
        })

    def test_gestion_completa_abre_agenda_y_conserva_separado_el_compromiso_general(self):
        respuesta = self._post(
            requiere_visita='on', ingresa_tubo='on',
            evidencia_archivo=[SimpleUploadedFile('evidencia.png', PNG, content_type='image/png'),
                               SimpleUploadedFile('informe.pdf', b'%PDF-1.4\n', content_type='application/pdf')],
        )
        etapa = AtencionCaso.objects.get()
        url_agenda = reverse('tubo_tablero')
        self.assertRedirects(respuesta, f'{url_agenda}?etapa={etapa.pk}')
        self.assertFalse(etapa.ingresa_tubo)
        self.assertFalse(Compromiso.objects.exists())
        self.assertFalse(etapa.evidencias.exists())
        detalle = reverse('detalle_caso', args=[self.caso.pk])
        agenda = self.client.get(f'{url_agenda}?etapa={etapa.pk}')
        self.assertTrue(agenda.context['modal_abierto'])
        self.assertIn('Canasta de alimentos', agenda.context['form'].initial['descripcion'])
        self.assertContains(agenda, f'name="etapa" value="{etapa.pk}"')
        fecha_sugerida = agenda.context['form'].initial['fecha_compromiso'].isoformat()
        self.assertContains(agenda, f'value="{fecha_sugerida}"')

        publicado = self._publicar_compromiso(etapa=etapa.pk)
        self.assertEqual(publicado.status_code, 302, publicado.context and publicado.context['form'].errors)
        compromiso = Compromiso.objects.get(etapa_social=etapa)
        etapa.refresh_from_db()
        self.assertContains(self.client.get(detalle), f'?compromiso={compromiso.pk}')
        self.assertContains(self.client.get(detalle), 'Crear compromiso desde este caso')

        segunda = self._post()
        self.assertEqual(segunda.status_code, 302)
        segunda_etapa = self.caso.atenciones.get(etapa=2)
        self.assertEqual(self._publicar_compromiso(etapa=segunda_etapa.pk).status_code, 302)
        self.assertEqual(self._publicar_compromiso(etapa=segunda_etapa.pk).status_code, 302)
        self.assertEqual(Compromiso.objects.filter(etapa_social=segunda_etapa).count(), 2)

        self.assertEqual(self._publicar_compromiso(caso=self.caso.pk).status_code, 302)
        general = Compromiso.objects.get(caso_social=self.caso, etapa_social__isnull=True)
        self.assertContains(self.client.get(detalle), f'Ver compromiso #{general.pk}')

    def test_editar_gestion_conserva_vinculos_y_puede_abrir_otro_compromiso(self):
        self._post()
        etapa = AtencionCaso.objects.get()
        self._publicar_compromiso(etapa=etapa.pk)
        compromiso = Compromiso.objects.get(etapa_social=etapa)
        url = reverse('editar_etapa_social', args=[self.caso.pk, etapa.pk])
        self.assertTrue(self.client.get(url).context['form'].fields['ingresa_tubo'].disabled)
        respuesta = self._editar(etapa, crear_compromiso='on')
        self.assertRedirects(respuesta, f"{reverse('tubo_tablero')}?etapa={etapa.pk}")
        etapa.refresh_from_db()
        self.assertEqual(etapa.servicio, 'Entrega actualizada')
        self.assertEqual(list(etapa.compromisos.all()), [compromiso])
        compromiso.delete(user=self.user)
        self.assertFalse(self.client.get(url).context['form'].fields['ingresa_tubo'].disabled)

    def test_selector_solo_ofrece_gestiones_del_caso_y_rechaza_una_relacion_cruzada(self):
        self._post()
        etapa = self.caso.atenciones.get()
        sugerencias = self.client.get(reverse('sugerir_casos_compromiso'), {
            'q': f'Caso #{self.caso.pk}', 'territorio': self.delegacion.pk,
        })
        self.assertEqual(sugerencias.status_code, 200)
        self.assertEqual([gestion['id'] for gestion in sugerencias.json()['resultados'][0]['gestiones']], [etapa.pk])

        otro_caso = CasoSocial.objects.create(
            nombre_vecino='Otra Vecina', rut_vecino='12345679-3',
            direccion='Calle Norte', telefono='+56911112223', delegacion=self.delegacion,
        )
        respuesta = self._publicar_compromiso(caso=otro_caso.pk, etapa_social=etapa.pk)
        self.assertIn('etapa_social', respuesta.context['form'].errors)
        self.assertFalse(Compromiso.objects.exists())

    def test_edicion_restringida_al_creador_y_perfiles_supervisores(self):
        self._post()
        etapa = AtencionCaso.objects.get()
        url = reverse('editar_etapa_social', args=[self.caso.pk, etapa.pk])
        self.assertEqual(self.client.get(url).status_code, 200)

        otro = User.objects.create_user(username='otro-gestor')
        perfil = otro.security_profile
        perfil.correo_verificado = True
        perfil.delegacion = self.delegacion
        perfil.save(update_fields=['correo_verificado', 'delegacion'])
        rol_gestor = rol.objects.get(nombre='Gestor tubo')
        asignacion = UserRole.objects.create(user=otro, rol=rol_gestor)
        self.client.force_login(otro)
        self.assertEqual(self.client.get(url).status_code, 403)
        supervisor, _ = rol.objects.get_or_create(nombre='Rol de supervisión social')
        supervisor.permisos.add(permiso.objects.get(codigo='social.editar_etapas_ajenas'))
        asignacion.rol = supervisor
        asignacion.save(update_fields=['rol'])
        supervisor.permisos.remove(*permiso.objects.filter(codigo__in=['social.edit', 'social.manage']))
        self.assertEqual(self.client.get(url).status_code, 403)
        supervisor.permisos.add(permiso.objects.get(codigo='social.edit'))
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_sin_marcar_tubo_no_crea_compromiso(self):
        self.assertEqual(self._post().status_code, 302)
        self.assertEqual(Compromiso.objects.count(), 0)
        self.assertEqual(Evidencia.objects.count(), 0)

    def test_subtipo_de_otro_tipo_no_guarda_la_gestion(self):
        respuesta = self._post(subtipo_atencion=self.otro_subtipo.pk)
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(AtencionCaso.objects.count(), 0)

    def test_subtipo_sin_tipo_no_guarda_la_gestion(self):
        respuesta = self._post(tipo_atencion='', subtipo_atencion=self.subtipo.pk)

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(AtencionCaso.objects.count(), 0)

    def test_tipo_atencion_es_obligatorio(self):
        respuesta = self._post(tipo_atencion='', subtipo_atencion='')

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(AtencionCaso.objects.count(), 0)

    def test_subtipo_se_mantiene_opcional(self):
        respuesta = self._post(subtipo_atencion='')

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(AtencionCaso.objects.count(), 1)
        self.assertIsNone(AtencionCaso.objects.get().subtipo_atencion)

    def test_editar_gestion_responde_con_modal_y_errores_en_el_formulario(self):
        self._post()
        etapa = self.caso.atenciones.get()
        url = reverse('editar_etapa_social', args=[self.caso.pk, etapa.pk])
        ajax = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        respuesta = self.client.get(url, **ajax)
        self.assertContains(respuesta, 'data-modal-form')
        self.assertNotContains(respuesta, 'evidencia_archivo')
        respuesta = self.client.post(url, {'servicio': ''}, **ajax)
        self.assertContains(respuesta, 'data-modal-form', status_code=400)

    def test_evidencias_de_gestion_se_agrupan_por_compromiso_y_conservan_historicas(self):
        self._post()
        etapa = self.caso.atenciones.get()
        for _ in range(2):
            self._publicar_compromiso(etapa=etapa.pk)
        for compromiso in etapa.compromisos.all():
            Evidencia.objects.create(
                titulo=f'Adjunto {compromiso.pk}', imagen=f'prueba-{compromiso.pk}.pdf',
                delegacion=self.delegacion, compromiso=compromiso,
            )
        etapa.evidencias.add(Evidencia.objects.create(
            titulo='Adjunto histórico', imagen='historico.pdf', delegacion=self.delegacion,
        ))
        url = reverse('evidencias_etapa_social', args=[self.caso.pk, etapa.pk])
        self.assertEqual(self.client.get(url).status_code, 403)
        rol.objects.get(nombre='Gestor tubo').permisos.add(permiso.objects.get(codigo='evidencias.view'))
        contenido = self.client.get(url)
        self.assertContains(contenido, 'Adjunto histórico')
        for compromiso in etapa.compromisos.all():
            self.assertContains(contenido, f'COMP-{compromiso.pk}')
            self.assertContains(contenido, f'Adjunto {compromiso.pk}')

    def test_busqueda_social_devuelve_solo_resultados_y_paginacion(self):
        respuesta = self.client.get(reverse('lista_casos'), {
            'q': 'Caso #' + str(self.caso.pk), 'social_fragmento': '1',
        }, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertContains(respuesta, 'id="social-resultados"')
        self.assertContains(respuesta, 'Vecina Tubo')
        self.assertContains(respuesta, 'Total de resultados: 1')
        self.assertNotContains(respuesta, 'data-smart-search')
        self.assertNotContains(respuesta, 'social_fragmento')

    def test_modal_incluye_los_campos_nuevos(self):
        respuesta = self.client.get(
            reverse('agregar_atencion', args=[self.caso.pk]),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, 'evidencia_archivo')
        for etiqueta in ['Tipo de atención', 'Subtipo de atención', 'Requiere visita', 'tubo de trabajo']:
            self.assertContains(respuesta, etiqueta)
        self.assertContains(respuesta, f'data-tipo="{self.tipo.pk}"')
        self.assertContains(respuesta, f'data-tipo="{self.otro_tipo.pk}"')

    def test_endpoint_devuelve_solo_organizaciones_presididas_por_vecino(self):
        from vecinosApp.forms import JuntaVecinalForm

        self.junta.presidente_vecino = None
        self.junta.save(update_fields=['presidente_vecino'])
        form = JuntaVecinalForm(data={
            'nombre': self.junta.nombre,
            'territorio': self.delegacion.pk,
            'presidente_vecino': self.vecino.pk,
            'secretario': '',
            'tesorero': '',
            'activa': 'on',
        }, instance=self.junta)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()

        respuesta = self.client.get(
            reverse('organizaciones_presididas', args=[self.vecino.pk]),
            secure=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            [item['id'] for item in respuesta.json()['results']],
            [self.junta.pk],
        )

    def test_endpoint_no_devuelve_organizaciones_inactivas(self):
        self.junta.activa = False
        self.junta.save(update_fields=['activa'])

        respuesta = self.client.get(
            reverse('organizaciones_presididas', args=[self.vecino.pk]),
            secure=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()['results'], [])


class CasoSocialSolicitanteTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Organizaciones', encargado='Ana Organización',
            direccion='Calle 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.vecino = Vecino.objects.create(
            nombre='Juan Pérez', rut='12345678-5', direccion='Calle 2',
            telefono='+56912345678', territorio=self.delegacion,
        )
        self.otro_vecino = Vecino.objects.create(
            nombre='María Soto', rut='11111111-1', direccion='Calle 2B',
            telefono='+56911111111', territorio=self.delegacion,
        )
        self.junta = JuntaVecinal.objects.create(
            nombre='Junta Los Aromos', direccion='Calle 3',
            territorio=self.delegacion, presidente_vecino=self.vecino,
        )

    def _datos(self, **extra):
        datos = {
            'vecino': self.vecino.pk,
            'rut_vecino': '12345678-5',
            'nombre_vecino': 'Juan Pérez',
            'direccion': 'Calle 4',
            'telefono': '+56912345678',
            'tipo_solicitante': CasoSocial.TIPO_PRESIDENTE,
            'organizacion': self.junta.pk,
        }
        datos.update(extra)
        return datos

    def test_presidente_con_organizacion_es_valido(self):
        form = CasoSocialForm(data=self._datos(), delegacion=self.delegacion)
        self.assertTrue(form.is_valid(), form.errors)
        caso = form.save()
        self.assertEqual(caso.tipo_solicitante, CasoSocial.TIPO_PRESIDENTE)
        self.assertEqual(caso.organizacion, self.junta)

    def test_presidente_sin_organizacion_es_invalido(self):
        form = CasoSocialForm(
            data=self._datos(organizacion=''), delegacion=self.delegacion,
        )
        self.assertFalse(form.is_valid())
        self.assertIn('organizacion', form.errors)

    def test_presidente_con_rut_que_no_preside_es_invalido(self):
        form = CasoSocialForm(
            data=self._datos(
                vecino=self.otro_vecino.pk, rut_vecino='11111111-1',
                nombre_vecino='María Soto',
            ),
            delegacion=self.delegacion,
        )
        self.assertFalse(form.is_valid())
        self.assertIn('organizacion', form.errors)

    def test_queryset_solo_ofrece_juntas_presididas_por_el_vecino(self):
        otra_junta = JuntaVecinal.objects.create(
            nombre='Junta de otra persona', direccion='Calle 5',
            territorio=self.delegacion, presidente_vecino=self.otro_vecino,
        )
        MiembroDirectiva.objects.create(
            junta=otra_junta, vecino=self.vecino,
            cargo=MiembroDirectiva.PRESIDENTE, activo=True,
        )
        form = CasoSocialForm(data=self._datos(), delegacion=self.delegacion)

        self.assertIn(self.junta, form.fields['organizacion'].queryset)
        self.assertNotIn(otra_junta, form.fields['organizacion'].queryset)
        self.assertIn('data-organizaciones-url', str(form['organizacion']))

    def test_post_rechaza_organizacion_presidida_por_otro_vecino(self):
        otra_junta = JuntaVecinal.objects.create(
            nombre='Junta de otra persona', direccion='Calle 5',
            territorio=self.delegacion, presidente_vecino=self.otro_vecino,
        )
        form = CasoSocialForm(
            data=self._datos(organizacion=otra_junta.pk),
            delegacion=self.delegacion,
        )

        self.assertFalse(form.is_valid())
        self.assertIn('organizacion', form.errors)

    def test_edicion_conserva_organizacion_historica_no_elegible(self):
        caso = CasoSocial.objects.create(
            rut_vecino=self.vecino.rut,
            nombre_vecino=self.vecino.nombre,
            direccion=self.vecino.direccion,
            telefono=self.vecino.telefono,
            vecino=self.vecino,
            tipo_solicitante=CasoSocial.TIPO_PRESIDENTE,
            organizacion=self.junta,
            delegacion=self.delegacion,
        )
        self.junta.presidente_vecino = self.otro_vecino
        self.junta.save(update_fields=['presidente_vecino'])

        form = CasoSocialForm(
            data=self._datos(),
            instance=caso,
            delegacion=self.delegacion,
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertTrue(form.organizacion_historica)

    def test_persona_natural_no_asocia_organizacion(self):
        form = CasoSocialForm(
            data=self._datos(tipo_solicitante=CasoSocial.TIPO_NATURAL),
            delegacion=self.delegacion,
        )
        self.assertFalse(form.is_valid())
        self.assertIn('organizacion', form.errors)

        form = CasoSocialForm(
            data=self._datos(tipo_solicitante=CasoSocial.TIPO_NATURAL, organizacion=''),
            delegacion=self.delegacion,
        )
        self.assertTrue(form.is_valid(), form.errors)

