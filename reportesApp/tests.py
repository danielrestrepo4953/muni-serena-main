from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from agenda_colectiva.models import Compromiso
from atencion_social.models import CasoSocial
from correspondenciaApp.models import Carta
from evidenciasApp.models import Evidencia
from ficha_desempeno.models import Funcionario
from gestion_institucional.models import Delegacion
from rolCRUDApp.models import UserRole, permiso, rol
from vecinosApp.models import JuntaVecinal, Vecino

User = get_user_model()


class ReportesAislamientoTests(TestCase):
    def setUp(self):
        self.delegacion_a = Delegacion.objects.create(
            nombre='Reportes A', encargado='Ana A', direccion='Calle A 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.delegacion_b = Delegacion.objects.create(
            nombre='Reportes B', encargado='Beto B', direccion='Calle B 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.user = User.objects.create_user(
            username='repuser', email='rep@example.org', password='Municipal@2026Segura',
        )
        perfil = self.user.security_profile
        perfil.correo_verificado = True
        perfil.delegacion = self.delegacion_a
        perfil.save(update_fields=['correo_verificado', 'delegacion'])
        cargo = rol.objects.create(nombre='Reportero', descripcion='Ve reportes')
        cargo.permisos.add(*permiso.objects.filter(codigo='reportes.view'))
        UserRole.objects.create(user=self.user, rol=cargo)
        self.client.force_login(self.user)

        for i, delegacion in enumerate((self.delegacion_a, self.delegacion_b)):
            Vecino.objects.create(
                nombre=f'Vecino {i}', rut=f'1000000{i}-1', direccion='Calle x',
                telefono='+56911111111', territorio=delegacion,
            )
            CasoSocial.objects.create(
                rut_vecino=f'2000000{i}-1', nombre_vecino=f'Caso {i}', direccion='Calle x',
                telefono='+56922222222', delegacion=delegacion,
            )
            Evidencia.objects.create(
                titulo=f'Evidencia {i}', responsable='X', delegacion=delegacion,
                imagen='evidencias/pendientes/x.png',
            )
            Compromiso.objects.create(
                vecino=f'Compromiso {i}', telefono='+56933333333', territorio=delegacion,
                descripcion='Descripción de prueba', fecha_compromiso=timezone.localdate() + timedelta(days=5),
            )

    def test_reportes_solo_cuentan_la_propia_delegacion(self):
        respuesta = self.client.get(reverse('reportes'))
        contexto = respuesta.context
        self.assertEqual(contexto['total_vecinos'], 1)
        self.assertEqual(contexto['total_casos'], 1)
        self.assertEqual(contexto['total_evidencias'], 1)
        self.assertEqual(contexto['total_compromisos'], 1)
        self.assertEqual(contexto['total_delegaciones'], 1)


class BusquedaGlobalTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Búsqueda A', encargado='Ana A', direccion='Calle A 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.otra_delegacion = Delegacion.objects.create(
            nombre='Búsqueda B', encargado='Beto B', direccion='Calle B 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.user = User.objects.create_user(
            username='buscador', email='buscador@example.org',
            password='Municipal@2026Segura',
        )
        perfil = self.user.security_profile
        perfil.correo_verificado = True
        perfil.delegacion = self.delegacion
        perfil.rut = '12345678-5'
        perfil.save(update_fields=['correo_verificado', 'delegacion', 'rut'])
        cargo = rol.objects.create(nombre='Buscador', descripcion='Usa la búsqueda global')
        cargo.permisos.add(*permiso.objects.filter(codigo__in=[
            'reportes.view', 'juntas.view', 'cartas.view', 'usuarios.view',
            'actividades.view', 'atenciones.view',
        ]))
        UserRole.objects.create(user=self.user, rol=cargo)
        self.client.force_login(self.user)

        self.vecino = Vecino.objects.create(
            nombre='Vecino Búsqueda', rut='12345678-5', direccion='Calle 1',
            telefono='+56911111111', territorio=self.delegacion,
        )
        Vecino.objects.create(
            nombre='Vecino Otra Delegación', rut='22222222-2', direccion='Calle 2',
            telefono='+56999999999', territorio=self.otra_delegacion,
        )
        self.caso = CasoSocial.objects.create(
            rut_vecino='11111111-1', nombre_vecino='Caso Búsqueda',
            direccion='Calle 3', telefono='+56922222222', delegacion=self.delegacion,
        )
        funcionario = Funcionario.objects.create(
            nombre='Funcionario Búsqueda', cargo='Profesional',
            delegacion=self.delegacion,
        )
        self.compromiso = Compromiso.objects.create(
            vecino='Compromiso Búsqueda', telefono='+56933333333',
            territorio=self.delegacion, descripcion='Reparar luminaria pública',
            fecha_compromiso=timezone.localdate() + timedelta(days=5),
        )
        self.evidencia = Evidencia.objects.create(
            titulo='Evidencia Búsqueda', responsable='Responsable Prueba',
            delegacion=self.delegacion, imagen='evidencias/pendientes/x.png',
        )
        JuntaVecinal.objects.create(
            nombre='Junta Los Aromos', numero_personalidad_juridica='N° 4321',
            direccion='Calle 4', territorio=self.delegacion,
        )
        compromiso_carta = Compromiso.objects.create(
            vecino='Remitente Búsqueda',
            telefono='',
            territorio=self.delegacion,
            descripcion='Solicitud de poda',
            fecha_compromiso=timezone.localdate() + timedelta(days=15),
            tipo_tubo='Cartas',
        )
        self.carta = Carta.objects.create(
            remitente='Remitente Búsqueda', asunto='Solicitud de poda',
            territorio=self.delegacion, responsable=funcionario,
            compromiso=compromiso_carta,
        )

    def _buscar(self, consulta):
        return self.client.get(reverse('buscar_global'), {'q': consulta})

    def test_busca_por_rut_con_y_sin_formato(self):
        for consulta in ('12345678-5', '12.345.678-5', '123456785'):
            with self.subTest(consulta=consulta):
                respuesta = self._buscar(consulta)
                self.assertContains(respuesta, 'Vecino Búsqueda')
                self.assertNotContains(respuesta, 'Vecino Otra Delegación')

    def test_busca_por_rut_de_caso_social(self):
        respuesta = self._buscar('11.111.111-1')
        self.assertContains(respuesta, 'Caso Búsqueda')

    def test_busca_por_nombre(self):
        respuesta = self._buscar('Vecino Búsqueda')
        self.assertContains(respuesta, 'Vecino Búsqueda')

    def test_busca_por_codigo_de_compromiso(self):
        respuesta = self._buscar(f'COMP-{self.compromiso.pk}')
        self.assertContains(respuesta, 'Compromiso Búsqueda')

    def test_busca_por_codigo_de_evidencia(self):
        respuesta = self._buscar(self.evidencia.codigo)
        self.assertContains(respuesta, 'Evidencia Búsqueda')

    def test_busca_por_codigo_de_carta_y_numero_de_junta(self):
        respuesta = self._buscar(self.carta.codigo)
        self.assertContains(respuesta, 'Remitente Búsqueda')

        respuesta = self._buscar(str(self.carta.pk))
        self.assertContains(respuesta, 'Remitente Búsqueda')

        respuesta = self._buscar('4321')
        self.assertContains(respuesta, 'Junta Los Aromos')

    def test_busqueda_requiere_permiso_de_reportes(self):
        sin_permiso = User.objects.create_user(
            username='sinreportes', email='sinreportes@example.org',
            password='Municipal@2026Segura',
        )
        perfil = sin_permiso.security_profile
        perfil.correo_verificado = True
        perfil.save(update_fields=['correo_verificado'])
        self.client.force_login(sin_permiso)

        respuesta = self._buscar('Vecino Búsqueda')
        self.assertEqual(respuesta.status_code, 403)
