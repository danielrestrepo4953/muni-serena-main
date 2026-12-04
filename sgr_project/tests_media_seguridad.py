import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from evidenciasApp.models import Evidencia
from gestion_institucional.models import Delegacion
from rolCRUDApp.models import UserRole, permiso, rol


User = get_user_model()


class MediaDelegacionTests(TestCase):
    def setUp(self):
        self.media = tempfile.TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        self.override = override_settings(MEDIA_ROOT=self.media.name)
        self.override.enable()
        self.addCleanup(self.override.disable)

        self.delegacion_a = Delegacion.objects.create(
            nombre='Media A', encargado='A', direccion='A 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.delegacion_b = Delegacion.objects.create(
            nombre='Media B', encargado='B', direccion='B 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.user_a = User.objects.create_user(
            username='mediaa', email='mediaa@example.org', password='Municipal@2026Segura',
        )
        self.user_b = User.objects.create_user(
            username='mediab', email='mediab@example.org', password='Municipal@2026Segura',
        )
        self.user_a.security_profile.delegacion = self.delegacion_a
        self.user_a.security_profile.delegaciones_autorizadas.set([self.delegacion_a])
        self.user_a.security_profile.correo_verificado = True
        self.user_a.security_profile.save()
        self.user_b.security_profile.delegacion = self.delegacion_b
        self.user_b.security_profile.delegaciones_autorizadas.set([self.delegacion_b])
        self.user_b.security_profile.correo_verificado = True
        self.user_b.security_profile.save()

        lector = rol.objects.create(nombre='Lector de evidencias')
        lector.permisos.add(permiso.objects.get(codigo='evidencias.view'))
        UserRole.objects.create(user=self.user_a, rol=lector)
        UserRole.objects.create(user=self.user_b, rol=lector)

        self.ruta = 'evidencias/test_media.txt'
        archivo = Path(self.media.name) / self.ruta
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text('evidencia de prueba', encoding='utf-8')
        self.evidencia = Evidencia.objects.create(
            titulo='Evidencia media',
            responsable='Funcionario',
            imagen=self.ruta,
            delegacion=self.delegacion_a,
            subido_por=self.user_a,
        )

    def test_dueno_y_misma_delegacion_pueden_ver(self):
        self.client.force_login(self.user_a)
        response = self.client.get(reverse('media', kwargs={'path': self.ruta}))
        self.assertEqual(response.status_code, 200)
        response.close()

    def test_otra_delegacion_no_puede_ver(self):
        self.client.force_login(self.user_b)
        response = self.client.get(reverse('media', kwargs={'path': self.ruta}))
        self.assertEqual(response.status_code, 404)

    def test_archivo_no_registrado_no_se_sirve(self):
        self.client.force_login(self.user_a)
        response = self.client.get(reverse('media', kwargs={'path': 'evidencias/no-registrado.txt'}))
        self.assertEqual(response.status_code, 404)

    def test_anonimo_redirige_al_login(self):
        response = self.client.get(reverse('media', kwargs={'path': self.ruta}))
        self.assertEqual(response.status_code, 302)
