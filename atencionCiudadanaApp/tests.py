from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import include, path
from sgr_project.urls import urlpatterns as rutas_publicas

from catalogosApp.models import SubAtencion, TipoAtencion
from gestion_institucional.models import Delegacion
from .models import AtencionCiudadana

User = get_user_model()


urlpatterns = [*rutas_publicas, path('atencion/', include('atencionCiudadanaApp.urls'))]


class RutasRetiradasTests(TestCase):
    def test_no_se_publica_el_modulo_deprecado(self):
        from django.urls import Resolver404, resolve

        with self.assertRaises(Resolver404):
            resolve('/atencion/')


@override_settings(ROOT_URLCONF=__name__)
class AtencionCiudadanaTests(TestCase):
    password = 'Municipal@2026Segura'

    def setUp(self):
        self.user = User.objects.create_superuser(
            username='operador_atencion',
            email='operador@example.org',
            password=self.password,
        )
        self.user.security_profile.correo_verificado = True
        self.user.security_profile.save(update_fields=['correo_verificado'])

        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Centro', encargado='Encargado', direccion='Calle 1',
        )
        self.tipo = TipoAtencion.objects.create(nombre='Trámite', descripcion='Trámites municipales')
        self.sub = SubAtencion.objects.create(nombre='Permiso', tipo_atencion=self.tipo)
        self.otro_tipo = TipoAtencion.objects.create(nombre='Reclamo', descripcion='Reclamos')
        self.otro_sub = SubAtencion.objects.create(nombre='Reclamo vial', tipo_atencion=self.otro_tipo)

    def _post(self, **overrides):
        data = {
            'solicitante': 'Juan Pérez',
            'tipo': self.tipo.pk,
            'subatencion': self.sub.pk,
            'descripcion': 'Solicitud de permiso de edificación.',
            'delegacion': self.delegacion.pk,
        }
        data.update(overrides)
        return self.client.post('/atencion/crear/', data)

    def test_crear_atencion_con_contexto_y_datos_automaticos(self):
        self.user.security_profile.delegacion = self.delegacion
        self.user.security_profile.save(update_fields=['delegacion'])
        self.client.force_login(self.user)

        response = self._post()
        self.assertEqual(response.status_code, 302)
        atencion = AtencionCiudadana.objects.get()
        self.assertEqual(atencion.usuario_responsable, self.user)
        self.assertEqual(atencion.delegacion, self.delegacion)
        self.assertIsNotNone(atencion.fecha_registro)

    def test_subatencion_debe_corresponder_al_tipo(self):
        self.client.force_login(self.user)
        response = self._post(subatencion=self.otro_sub.pk)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(AtencionCiudadana.objects.count(), 0)
        self.assertContains(response, 'no corresponde al tipo')

    def test_solicitante_con_caracteres_invalidos_se_rechaza(self):
        self.client.force_login(self.user)
        response = self._post(solicitante='Juan 123')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(AtencionCiudadana.objects.count(), 0)

    def test_codigos_se_generan_en_catalogos(self):
        self.assertTrue(self.delegacion.codigo.startswith('DEL-'))
        self.assertTrue(self.tipo.codigo.startswith('TAT-'))
        self.assertTrue(self.sub.codigo.startswith('SAT-'))

    def test_lista_atenciones_renderiza(self):
        self.client.force_login(self.user)
        AtencionCiudadana.objects.create(
            solicitante='Vecino Prueba', tipo=self.tipo, subatencion=self.sub,
            descripcion='Atención de prueba', delegacion=self.delegacion,
            usuario_responsable=self.user,
        )
        response = self.client.get('/atencion/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Vecino Prueba')

    def test_exportar_atenciones_excel(self):
        self.client.force_login(self.user)
        AtencionCiudadana.objects.create(
            solicitante='Vecino Prueba', tipo=self.tipo, subatencion=self.sub,
            descripcion='Atención de prueba', delegacion=self.delegacion,
            usuario_responsable=self.user,
        )
        response = self.client.get('/atencion/exportar/')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Type'].startswith(
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        ))
        self.assertEqual(response.content[:2], b'PK')
