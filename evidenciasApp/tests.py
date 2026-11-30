import os
import tempfile

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from rolCRUDApp.models import UserRole, permiso, rol
from gestion_institucional.models import Delegacion
from .models import Evidencia

User = get_user_model()

PNG = (
    b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
    b'\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01'
    b'\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82'
)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class EvidenciaUploadTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Evidencias',
            encargado='Juan Pérez',
            direccion='Av. Evidencias 123',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.user = User.objects.create_user(
            username='eviuser',
            email='evi@example.org',
            password='Municipal@2026Segura',
            first_name='Eva',
            last_name='Morales',
        )
        profile = self.user.security_profile
        profile.correo_verificado = True
        profile.delegacion = self.delegacion
        profile.save(update_fields=['correo_verificado', 'delegacion'])

        cargo = rol.objects.create(nombre='Verificador evidencias', descripcion='Sube evidencias')
        cargo.permisos.add(*permiso.objects.filter(codigo__in=['evidencias.view', 'evidencias.create']))
        UserRole.objects.create(user=self.user, rol=cargo)
        self.client.force_login(self.user)

    def _subir(self, nombre='foto.png', contenido=PNG, content_type='image/png', origen='escritorio', **extra):
        archivo = SimpleUploadedFile(nombre, contenido, content_type=content_type)
        datos = {'titulo': 'Reparación de luminaria', 'origen': origen, 'imagen': archivo}
        datos.update(extra)
        return self.client.post(reverse('subir_evidencia'), datos)

    def test_subida_asigna_perfil_y_fecha_automaticos(self):
        respuesta = self._subir()
        self.assertEqual(respuesta.status_code, 302)
        evidencia = Evidencia.objects.get()
        self.assertEqual(evidencia.responsable, 'Eva Morales')
        self.assertEqual(evidencia.subido_por, self.user)
        self.assertEqual(evidencia.delegacion, self.delegacion)
        self.assertEqual(evidencia.origen, Evidencia.ORIGEN_ESCRITORIO)
        self.assertEqual(evidencia.fecha, timezone.localdate())
        self.assertIsNotNone(evidencia.subido_en)

    def test_subida_guarda_el_archivo_en_la_carpeta_pendientes(self):
        self._subir()
        evidencia = Evidencia.objects.get()
        self.assertTrue(evidencia.imagen.startswith('evidencias/pendientes/'))
        self.assertTrue(os.path.exists(os.path.join(settings.MEDIA_ROOT, evidencia.imagen)))

    def test_modal_desde_agenda_precarga_compromiso(self):
        from agenda_colectiva.models import Compromiso

        compromiso = Compromiso.objects.create(
            vecino='Vecina Evidencia', telefono='+56911112222',
            territorio=self.delegacion, responsable=self.user, descripcion='Compromiso para evidencia',
            fecha_compromiso=timezone.localdate(),
        )
        respuesta = self.client.get(
            reverse('subir_evidencia'),
            {'compromiso': compromiso.pk, 'volver': 'agenda'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn(f'Evidencia COMP-{compromiso.pk}', contenido)
        self.assertIn(f'value="{compromiso.pk}" selected', contenido)
        self.assertIn('name="volver" value="agenda"', contenido)
        self.assertIn('data-modal-form', contenido)

    def test_subida_desde_agenda_responde_para_recargar(self):
        from agenda_colectiva.models import Compromiso

        compromiso = Compromiso.objects.create(
            vecino='Vecino Evidencia', telefono='+56911112222',
            territorio=self.delegacion, responsable=self.user, descripcion='Compromiso con evidencia directa',
            fecha_compromiso=timezone.localdate(),
        )
        UserRole.objects.get(user=self.user).rol.permisos.add(permiso.objects.get(codigo='agenda.manage_own'))
        archivo = SimpleUploadedFile('foto.png', PNG, content_type='image/png')
        respuesta = self.client.post(
            reverse('subir_evidencia'),
            {
                'titulo': 'Evidencia desde agenda',
                'compromiso': compromiso.pk,
                'volver': 'agenda',
                'imagen': archivo,
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(respuesta.status_code, 200)
        datos = respuesta.json()
        self.assertTrue(datos['ok'])
        self.assertTrue(datos['recargar'])
        self.assertEqual(Evidencia.objects.filter(compromiso=compromiso).count(), 1)


    def test_validar_mueve_el_archivo_a_la_carpeta_del_estado(self):
        self._subir()
        evidencia = Evidencia.objects.get()

        cargo = rol.objects.filter(nombre='Verificador evidencias').first()
        cargo.valida_evidencias = True
        cargo.save(update_fields=['valida_evidencias'])
        cargo.permisos.add(*permiso.objects.filter(codigo='evidencias.edit'))

        self.client.post(reverse('validar_evidencia', args=[evidencia.pk]), {'estado': 'Aceptada'})

        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, 'Aceptada')
        self.assertTrue(evidencia.imagen.startswith('evidencias/aprobadas/'))
        self.assertTrue(os.path.exists(os.path.join(settings.MEDIA_ROOT, evidencia.imagen)))

    def test_correccion_exige_detalle_de_quince_caracteres(self):
        self._subir()
        evidencia = Evidencia.objects.get()
        cargo = rol.objects.filter(nombre='Verificador evidencias').first()
        cargo.valida_evidencias = True
        cargo.save(update_fields=['valida_evidencias'])
        cargo.permisos.add(*permiso.objects.filter(codigo='evidencias.edit'))

        self.client.post(reverse('validar_evidencia', args=[evidencia.pk]), {
            'estado': 'Corrección solicitada',
            'observacion': 'corto',
        })
        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, Evidencia.ESTADO_PENDIENTE)

        detalle = 'Falta adjuntar la fotografía completa del frente.'
        self.client.post(reverse('validar_evidencia', args=[evidencia.pk]), {
            'estado': 'Corrección solicitada',
            'observacion': detalle,
        })
        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, Evidencia.ESTADO_CORRECCION)
        self.assertEqual(evidencia.observacion, detalle)

    def test_formato_no_permitido_no_crea_evidencia(self):
        respuesta = self._subir(nombre='notas.exe', contenido=b'MZ', content_type='application/octet-stream')
        self.assertRedirects(respuesta, reverse('dashboard_evidencias'))
        self.assertEqual(Evidencia.objects.count(), 0)

    def test_movil_rechaza_documento(self):
        respuesta = self._subir(nombre='notas.pdf', contenido=b'%PDF-1.4', content_type='application/pdf', origen='movil')
        self.assertRedirects(respuesta, reverse('dashboard_evidencias'))
        self.assertEqual(Evidencia.objects.count(), 0)

    def test_escritorio_rechaza_documento(self):
        respuesta = self._subir(nombre='notas.pdf', contenido=b'%PDF-1.4', content_type='application/pdf', origen='escritorio')
        self.assertRedirects(respuesta, reverse('dashboard_evidencias'))
        self.assertEqual(Evidencia.objects.count(), 0)

    def test_titulo_al_azar_no_crea_evidencia(self):
        respuesta = self._subir(titulo='asdf qwer')
        self.assertRedirects(respuesta, reverse('dashboard_evidencias'))
        self.assertEqual(Evidencia.objects.count(), 0)

    def test_modal_get_devuelve_el_formulario(self):
        respuesta = self.client.get(reverse('subir_evidencia'), HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'data-modal-form')

    def test_modal_post_invalido_devuelve_400_con_errores(self):
        respuesta = self.client.post(
            reverse('subir_evidencia'),
            {'titulo': 'asdf qwer', 'origen': 'escritorio'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(respuesta.status_code, 400)
        self.assertContains(respuesta, 'data-modal-form', status_code=400)

    def test_modal_post_valido_responde_json_con_redirect(self):
        archivo = SimpleUploadedFile('foto.png', PNG, content_type='image/png')
        respuesta = self.client.post(
            reverse('subir_evidencia'),
            {'titulo': 'Reparación de luminaria', 'origen': 'escritorio', 'imagen': archivo},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()['redirect'], reverse('dashboard_evidencias'))
        self.assertEqual(Evidencia.objects.count(), 1)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class EvidenciaAislamientoTests(TestCase):
    def setUp(self):
        self.delegacion_a = Delegacion.objects.create(
            nombre='Delegación Evi A', encargado='Ana A', direccion='Calle A 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.delegacion_b = Delegacion.objects.create(
            nombre='Delegación Evi B', encargado='Beto B', direccion='Calle B 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.verificador = User.objects.create_user(
            username='veria', email='veria@example.org', password='Municipal@2026Segura',
        )
        perfil = self.verificador.security_profile
        perfil.correo_verificado = True
        perfil.delegacion = self.delegacion_a
        perfil.save(update_fields=['correo_verificado', 'delegacion'])
        cargo = rol.objects.create(
            nombre='Verificador A', descripcion='Valida evidencias', valida_evidencias=True,
        )
        cargo.permisos.add(*permiso.objects.filter(
            codigo__in=['evidencias.view', 'evidencias.create', 'evidencias.edit'],
        ))
        UserRole.objects.create(user=self.verificador, rol=cargo)
        self.client.force_login(self.verificador)

        self.evidencia_b = Evidencia.objects.create(
            titulo='Evidencia de otra delegación',
            responsable='Beto B',
            delegacion=self.delegacion_b,
            imagen='evidencias/pendientes/otra.png',
            estado=Evidencia.ESTADO_PENDIENTE,
        )

    def test_no_puede_validar_evidencia_de_otra_delegacion(self):
        respuesta = self.client.post(
            reverse('validar_evidencia', args=[self.evidencia_b.pk]), {'estado': 'Aceptada'}
        )
        self.assertEqual(respuesta.status_code, 404)
        self.evidencia_b.refresh_from_db()
        self.assertEqual(self.evidencia_b.estado, Evidencia.ESTADO_PENDIENTE)

    def test_dashboard_solo_muestra_evidencias_de_su_delegacion(self):
        respuesta = self.client.get(reverse('dashboard_evidencias'))
        self.assertNotContains(respuesta, 'Evidencia de otra delegación')

    def test_formulario_rechaza_archivo_no_imagen_con_extension_valida(self):
        falso = SimpleUploadedFile('foto.png', b'<html>no es imagen</html>', content_type='image/png')
        respuesta = self.client.post(
            reverse('subir_evidencia'), {'titulo': 'Evidencia falsa', 'imagen': falso}
        )
        self.assertRedirects(respuesta, reverse('dashboard_evidencias'))
        self.assertFalse(Evidencia.objects.filter(titulo='Evidencia falsa').exists())


class EvidenciasExcelTests(TestCase):
    def test_actividades_y_compromisos_admiten_excel(self):
        from io import BytesIO
        from zipfile import ZipFile

        from django.core.files.uploadedfile import SimpleUploadedFile

        from ActividadesApp.forms import ActividadForm
        from .forms import validar_adjunto_compromiso

        libro = BytesIO()
        with ZipFile(libro, 'w') as archivo:
            archivo.writestr('[Content_Types].xml', '<Types/>')
            archivo.writestr('xl/workbook.xml', '<workbook/>')
        contenido = libro.getvalue()
        formato_binario = bytes.fromhex('D0CF11E0A1B11AE1') + 'Workbook'.encode('utf-16-le')
        for nombre, datos in (('libro.xlsx', contenido), ('libro.xls', formato_binario)):
            with self.subTest(nombre=nombre):
                archivo = SimpleUploadedFile(nombre, datos)
                validar_adjunto_compromiso(archivo)
                self.assertEqual(archivo.tell(), 0)
                campo = ActividadForm.base_fields['evidencias']
                self.assertEqual(campo.clean([archivo])[0].name, nombre)
