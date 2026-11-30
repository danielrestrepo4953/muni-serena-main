from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import include, path
from sgr_project.urls import urlpatterns as rutas_publicas
from django.urls import reverse

from agenda_colectiva.models import Compromiso
from gestion_institucional.models import Delegacion
from .models import Trimestre


urlpatterns = [*rutas_publicas, path('calendario/', include('calendarioApp.urls'))]


class RutasRetiradasTests(TestCase):
    def test_no_se_publica_el_modulo_deprecado(self):
        from django.urls import Resolver404, resolve

        with self.assertRaises(Resolver404):
            resolve('/calendario/')


@override_settings(ROOT_URLCONF=__name__)
class TrimestreTests(TestCase):
    def setUp(self):
        admin = get_user_model().objects.create_superuser('admin-calendario', 'admin-calendario@example.test')
        perfil = admin.security_profile
        perfil.correo_verificado = True
        perfil.save(update_fields=['correo_verificado'])
        self.client.force_login(admin)

    def _trimestre(self, nombre, inicio, fin, activo=True):
        return Trimestre.objects.create(nombre=nombre, fecha_inicio=inicio, fecha_fin=fin, activo=activo)

    def test_crear_editar_y_restaurar_aplican_el_mismo_limite_inclusivo(self):
        origen = self._trimestre('Primer trimestre', date(2026, 1, 1), date(2026, 3, 31))
        datos = {
            'nombre': 'Segundo trimestre', 'fecha_inicio': '2026-03-31',
            'fecha_fin': '2026-06-30', 'activo': 'on',
        }
        ajax = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        crear = reverse('crear_trimestre')
        self.assertContains(self.client.post(crear, datos, **ajax), 'se superponen', status_code=400)

        self.client.post(crear, {**datos, 'fecha_inicio': '2026-04-01'}, **ajax)
        siguiente = Trimestre.objects.get(nombre=datos['nombre'])
        editar = reverse('editar_trimestre', args=[siguiente.pk])
        self.assertContains(self.client.post(editar, datos, **ajax), 'se superponen', status_code=400)

        origen.delete()
        self.client.post(editar, datos, **ajax)
        restaurar = reverse('papelera_restaurar', args=['trimestres', origen.pk])
        resultado = self.client.post(restaurar, follow=True)
        self.assertContains(resultado, 'se superponen')
        self.assertTrue(Trimestre.all_objects.get(pk=origen.pk).eliminado)

        datos.pop('activo')
        self.client.post(editar, datos, **ajax)
        self.client.post(restaurar)
        self.assertTrue(Trimestre.objects.filter(pk=origen.pk).exists())
        self.assertContains(
            self.client.post(editar, {**datos, 'activo': 'on'}, **ajax),
            'se superponen', status_code=400,
        )

    def test_cierre_solo_acepta_destino_activo_posterior_y_mueve_pendientes(self):
        origen = self._trimestre('Trimestre de origen', date(2026, 4, 1), date(2026, 6, 30))
        anterior = self._trimestre('Trimestre anterior', date(2026, 1, 1), date(2026, 3, 31))
        cerrado = self._trimestre('Trimestre cerrado', date(2026, 7, 1), date(2026, 8, 31), False)
        siguiente = self._trimestre('Trimestre siguiente', date(2026, 9, 1), date(2026, 12, 31))
        delegacion = Delegacion.objects.create(
            nombre='Delegación calendario', encargado='Ana Prueba', direccion='Calle Principal',
            tipo=Delegacion.TIPO_URBANA,
        )
        registros = [
            Compromiso.objects.create(
                vecino='Ana Prueba', territorio=delegacion, fecha_compromiso=origen.fecha_fin,
                descripcion='Compromiso de prueba', trimestre=origen, estado=estado,
            )
            for estado in (Compromiso.ESTADO_PENDIENTE, Compromiso.ESTADO_REALIZADO)
        ]
        url = reverse('cerrar_trimestre', args=[origen.pk])
        for destino in (anterior.pk, cerrado.pk, 'texto'):
            self.client.post(url, {'trimestre_destino_id': destino})
            origen.refresh_from_db()
            self.assertTrue(origen.activo)
            self.assertEqual(Compromiso.objects.filter(trimestre=origen).count(), 2)

        self.client.post(url)
        origen.refresh_from_db()
        self.assertFalse(origen.activo)
        for registro in registros:
            registro.refresh_from_db()
        self.assertEqual(registros[0].trimestre, siguiente)
        self.assertEqual(registros[1].trimestre, origen)
