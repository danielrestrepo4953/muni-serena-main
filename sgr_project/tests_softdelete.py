from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from agenda_colectiva.models import Compromiso
from gestion_institucional.models import Delegacion
from vecinosApp.models import Vecino, VecinoRutPrefijo

User = get_user_model()


class SoftDeleteCompromisoTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Papelera', encargado='Ana Papelera',
            direccion='Calle 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.admin = User.objects.create_superuser(
            username='papeleraadmin', email='papelera@example.org',
            password='Municipal@2026Segura',
        )
        self.admin.security_profile.correo_verificado = True
        self.admin.security_profile.save(update_fields=['correo_verificado'])
        self.client.force_login(self.admin)
        self.compromiso = Compromiso.objects.create(
            vecino='Vecino Papelera', telefono='+56911112222',
            territorio=self.delegacion,
            descripcion='Compromiso para probar la papelera y restauración',
            fecha_compromiso=timezone.localdate() + timedelta(days=5),
            responsable=self.admin,
        )

    def test_eliminar_compromiso_es_logico(self):
        respuesta = self.client.post(
            reverse('eliminar_compromiso', args=[self.compromiso.pk]),
        )
        self.assertEqual(respuesta.status_code, 302)
        self.assertFalse(Compromiso.objects.filter(pk=self.compromiso.pk).exists())
        recuperado = Compromiso.all_objects.get(pk=self.compromiso.pk)
        self.assertTrue(recuperado.eliminado)
        self.assertEqual(recuperado.eliminado_por, self.admin)

    def test_papelera_restaura_y_borra_definitivo(self):
        self.client.post(reverse('eliminar_compromiso', args=[self.compromiso.pk]))

        respuesta = self.client.get(reverse('papelera'))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Vecino Papelera')

        respuesta = self.client.post(reverse(
            'papelera_restaurar', args=['compromisos', self.compromiso.pk],
        ))
        self.assertRedirects(respuesta, reverse('papelera'))
        self.assertTrue(Compromiso.objects.filter(pk=self.compromiso.pk).exists())

        self.client.post(reverse('eliminar_compromiso', args=[self.compromiso.pk]))
        respuesta = self.client.post(reverse(
            'papelera_eliminar', args=['compromisos', self.compromiso.pk],
        ))
        self.assertRedirects(respuesta, reverse('papelera'))
        self.assertFalse(
            Compromiso.all_objects.filter(pk=self.compromiso.pk).exists()
        )

    def test_papelera_requiere_capacidad(self):
        usuario = User.objects.create_user(
            username='sinpapelera', email='sin@example.org',
            password='Municipal@2026Segura',
        )
        usuario.security_profile.correo_verificado = True
        usuario.security_profile.save(update_fields=['correo_verificado'])
        self.client.force_login(usuario)

        respuesta = self.client.get(reverse('papelera'))

        self.assertEqual(respuesta.status_code, 403)


class SoftDeleteVecinoTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Vecinos Papelera', encargado='Ana Vecina',
            direccion='Calle 2', tipo=Delegacion.TIPO_URBANA,
        )
        self.admin = User.objects.create_superuser(
            username='vecinosadmin', email='vecinos@example.org',
            password='Municipal@2026Segura',
        )
        self.admin.security_profile.correo_verificado = True
        self.admin.security_profile.save(update_fields=['correo_verificado'])
        self.client.force_login(self.admin)
        self.vecino = Vecino.objects.create(
            nombre='Vecino Recuperable', rut='12.345.678-5',
            direccion='Calle 3', telefono='+56911112222',
            territorio=self.delegacion,
        )

    def test_vecino_eliminado_oculta_indice_de_rut(self):
        self.assertTrue(VecinoRutPrefijo.objects.filter(vecino=self.vecino).exists())

        self.client.post(reverse('eliminar_vecino', args=[self.vecino.pk]))

        self.assertFalse(Vecino.objects.filter(pk=self.vecino.pk).exists())
        self.assertFalse(VecinoRutPrefijo.objects.filter(vecino_id=self.vecino.pk).exists())
        self.assertTrue(Vecino.all_objects.get(pk=self.vecino.pk).eliminado)

        self.client.post(reverse(
            'papelera_restaurar', args=['vecinos', self.vecino.pk],
        ))
        self.assertTrue(Vecino.objects.filter(pk=self.vecino.pk).exists())
        self.assertTrue(VecinoRutPrefijo.objects.filter(vecino_id=self.vecino.pk).exists())
