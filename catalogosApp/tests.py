from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from rolCRUDApp.models import UserRole, permiso, rol
from .forms import AreaApoyoForm
from .models import AreaApoyo

User = get_user_model()


class AreaApoyoTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username='adminareas', email='adminareas@example.org', password='Municipal@2026Segura',
        )
        perfil_admin = self.admin.security_profile
        perfil_admin.correo_verificado = True
        perfil_admin.debe_cambiar_contrasena = False
        perfil_admin.save(update_fields=['correo_verificado', 'debe_cambiar_contrasena'])
        self.delegado = User.objects.create_user(
            username='delegadoareas', email='delegadoareas@example.org', password='Municipal@2026Segura',
        )
        perfil = self.delegado.security_profile
        perfil.correo_verificado = True
        perfil.save(update_fields=['correo_verificado'])
        rol_delegado = rol.objects.create(nombre='Delegado con permisos de catálogo', descripcion='Pruebas')
        rol_delegado.permisos.add(*permiso.objects.filter(codigo__in=[
            'catalogos.view', 'catalogos.create', 'catalogos.edit', 'catalogos.delete',
        ]))
        UserRole.objects.create(user=self.delegado, rol=rol_delegado)

    def test_descripcion_admite_hasta_doscientos_caracteres(self):
        form = AreaApoyoForm(data={
            'nombre': 'Área Apoyo Test',
            'descripcion': 'x' * 200,
        })

        self.assertTrue(form.is_valid(), form.errors)

    def test_descripcion_mayor_a_doscientos_caracteres_se_rechaza(self):
        form = AreaApoyoForm(data={
            'nombre': 'Área Apoyo Test',
            'descripcion': 'x' * 201,
        })

        self.assertFalse(form.is_valid())
        self.assertIn('descripcion', form.errors)

    def test_usuarios_son_opcionales_y_multiples(self):
        area = AreaApoyo.objects.create(nombre='Área de apoyo sin usuarios')
        self.assertEqual(area.usuarios.count(), 0)
        area.usuarios.add(self.admin, self.delegado)
        self.assertSetEqual(set(area.usuarios.all()), {self.admin, self.delegado})

    def test_listado_solo_muestra_acciones_al_administrador(self):
        area = AreaApoyo.objects.create(nombre='Área de apoyo para permisos')
        self.client.force_login(self.admin)
        respuesta_admin = self.client.get(reverse('areas_apoyo_lista'), secure=True)
        self.assertEqual(respuesta_admin.status_code, 200)
        self.assertContains(respuesta_admin, 'sgr-modal-form.js')
        self.assertContains(respuesta_admin, 'Nueva área de apoyo')
        self.assertContains(respuesta_admin, reverse('editar_area_apoyo', args=[area.pk]))
        self.assertContains(respuesta_admin, reverse('eliminar_area_apoyo', args=[area.pk]))

        self.client.force_login(self.delegado)
        respuesta_delegado = self.client.get(reverse('areas_apoyo_lista'), secure=True)
        self.assertEqual(respuesta_delegado.status_code, 200)
        self.assertNotContains(respuesta_delegado, 'Nueva área de apoyo')
        self.assertNotContains(respuesta_delegado, reverse('editar_area_apoyo', args=[area.pk]))
        self.assertNotContains(respuesta_delegado, reverse('eliminar_area_apoyo', args=[area.pk]))

    def test_modal_crear_area_y_guardar_devuelve_redireccion_ajax(self):
        self.client.force_login(self.admin)
        respuesta_modal = self.client.get(
            reverse('crear_area_apoyo'),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
            secure=True,
        )
        self.assertEqual(respuesta_modal.status_code, 200)
        self.assertContains(respuesta_modal, 'data-modal-form')
        self.assertContains(respuesta_modal, 'maxlength="20"')
        self.assertContains(respuesta_modal, 'maxlength="200"')
        self.assertContains(respuesta_modal, 'data-area-apoyo-user-search')
        self.assertContains(respuesta_modal, 'data-area-apoyo-user-option')
        self.assertContains(respuesta_modal, 'data-username="adminareas"')

        respuesta_guardado = self.client.post(
            reverse('crear_area_apoyo'),
            {
                'nombre': 'Área creada modal',
                'descripcion': 'Descripción de prueba',
                'estado': 'on',
                'usuarios': [self.delegado.pk],
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
            secure=True,
        )

        self.assertEqual(respuesta_guardado.status_code, 200)
        self.assertEqual(respuesta_guardado.json()['redirect'], reverse('areas_apoyo_lista'))
        area = AreaApoyo.objects.get(nombre='Área creada modal')
        self.assertQuerySetEqual(area.usuarios.all(), [self.delegado], transform=lambda user: user)

    def test_editar_area_carga_datos_y_actualiza_la_misma_fila(self):
        area = AreaApoyo.objects.create(
            nombre='Área original', descripcion='Descripción original', estado=True,
        )
        area.usuarios.add(self.delegado)
        self.client.force_login(self.admin)

        respuesta_modal = self.client.get(
            reverse('editar_area_apoyo', args=[area.pk]),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
            secure=True,
        )

        self.assertEqual(respuesta_modal.status_code, 200)
        self.assertContains(respuesta_modal, 'data-modal-form')
        self.assertContains(respuesta_modal, 'value="Área original"')
        self.assertContains(
            respuesta_modal,
            f'name="usuarios" value="{self.delegado.pk}" id="id_usuarios_1" checked',
        )

        respuesta_guardado = self.client.post(
            reverse('editar_area_apoyo', args=[area.pk]),
            {
                'nombre': 'Área actualizada',
                'descripcion': 'Descripción actualizada',
                'estado': 'on',
                'usuarios': [self.admin.pk],
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
            secure=True,
        )

        self.assertEqual(respuesta_guardado.status_code, 200)
        self.assertEqual(respuesta_guardado.json()['redirect'], reverse('areas_apoyo_lista'))
        self.assertEqual(AreaApoyo.objects.count(), 1)
        area.refresh_from_db()
        self.assertEqual(area.nombre, 'Área actualizada')
        self.assertEqual(list(area.usuarios.values_list('pk', flat=True)), [self.admin.pk])

    def test_eliminar_area_por_ajax_elimina_y_devuelve_confirmacion(self):
        area = AreaApoyo.objects.create(nombre='Área para eliminar')
        self.client.force_login(self.admin)
        listado = self.client.get(reverse('areas_apoyo_lista'), secure=True)
        self.assertContains(listado, 'data-ajax-delete')
        self.assertContains(listado, 'data-confirm=')

        respuesta = self.client.post(
            reverse('eliminar_area_apoyo', args=[area.pk]),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
            secure=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.json()['deleted'])
        self.assertEqual(respuesta.json()['redirect'], reverse('areas_apoyo_lista'))
        self.assertFalse(AreaApoyo.objects.filter(pk=area.pk).exists())

    def test_solo_administrador_puede_usar_rutas_de_escritura(self):
        self.client.force_login(self.delegado)
        area = AreaApoyo.objects.create(nombre='Área protegida')
        rutas = [
            ('crear_area_apoyo', ()),
            ('editar_area_apoyo', (area.pk,)),
            ('eliminar_area_apoyo', (area.pk,)),
        ]
        for nombre_ruta, argumentos in rutas:
            with self.subTest(ruta=nombre_ruta):
                respuesta = self.client.post(reverse(nombre_ruta, args=argumentos), {})
                self.assertEqual(respuesta.status_code, 403)
        self.assertTrue(AreaApoyo.objects.filter(pk=area.pk).exists())

    def test_administrador_puede_crear_area_sin_usuarios(self):
        self.client.force_login(self.admin)
        respuesta = self.client.post(reverse('crear_area_apoyo'), {
            'nombre': 'Área test admin',
            'descripcion': 'Descripción de prueba',
            'estado': 'on',
        }, secure=True)

        self.assertEqual(respuesta.status_code, 302)
        area = AreaApoyo.objects.get(nombre='Área test admin')
        self.assertEqual(area.usuarios.count(), 0)
        self.assertTrue(area.estado)

class RetiroTipoAtencionTests(TestCase):
    def setUp(self):
        from .models import TipoAtencion, SubAtencion
        self.tipo = TipoAtencion.objects.create(nombre='Orientación vecinal')
        self.sub = SubAtencion.objects.create(nombre='Participación', tipo_atencion=self.tipo)
        self.user = User.objects.create_superuser(username='catalogos-prueba')
        self.user.security_profile.correo_verificado = True
        self.user.security_profile.save()
        self.client.force_login(self.user)

    def retirar(self):
        respuesta = self.client.post(reverse('eliminar_tipo', args=[self.tipo.pk]), secure=True)
        self.assertRedirects(respuesta, reverse('tipos_lista'), fetch_redirect_response=False)
        listado = self.client.get(reverse('tipos_lista'), secure=True)
        self.assertNotIn(self.tipo, listado.context['tipos'])

    def test_gestion_conserva_la_observacion_y_clasificacion(self):
        from atencion_social.models import AtencionCaso, CasoSocial
        caso = CasoSocial.objects.create(nombre_vecino='Persona de prueba')
        gestion = AtencionCaso.objects.create(caso=caso, etapa=1, fecha='2026-12-12',
            servicio='Orientación', observacion='Se realizó la visita.', tipo_atencion=self.tipo,
            subtipo_atencion=self.sub)
        self.retirar()
        gestion.refresh_from_db()
        self.assertEqual(gestion.observacion, 'Se realizó la visita.')
        self.assertEqual(gestion.tipo_atencion_id, self.tipo.pk)
        self.assertEqual(gestion.subtipo_atencion_id, self.sub.pk)
        self.assertFalse(gestion.tipo_atencion.estado)
        self.assertFalse(gestion.subtipo_atencion.estado)

    def test_referencia_protegida_se_conserva(self):
        from atencionCiudadanaApp.models import AtencionCiudadana
        from gestion_institucional.models import Delegacion
        atencion = AtencionCiudadana.objects.create(tipo=self.tipo, subatencion=self.sub,
            delegacion=Delegacion.objects.create(nombre='Centro de prueba'), usuario_responsable=self.user)
        self.retirar()
        atencion.refresh_from_db()
        self.assertTrue(atencion.tipo.retirado)
        self.assertEqual(atencion.subatencion_id, self.sub.pk)

    def test_tipo_libre_se_elimina(self):
        from .models import TipoAtencion
        self.retirar()
        self.assertFalse(TipoAtencion.objects.filter(pk=self.tipo.pk).exists())
