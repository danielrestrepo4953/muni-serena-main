from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from ActividadesApp.models import Actividad
from agenda_colectiva.models import Compromiso
from correspondenciaApp.forms import CartaForm
from correspondenciaApp.models import Carta
from correspondenciaApp.services import crear_compromiso_automatico
from evidenciasApp.models import Evidencia
from ficha_desempeno.models import Funcionario
from gestion_institucional.models import Delegacion


class CartaCompromisoTests(TestCase):
    def setUp(self):
        self.territorio = Delegacion.objects.create(
            nombre='Cartas Prueba',
            encargado='Ana Prueba',
            direccion='Calle Prueba 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.user = get_user_model().objects.create_user(
            username='cartas_superuser',
            password='test-password',
            is_staff=True,
            is_superuser=True,
        )
        self.user.security_profile.correo_verificado = True
        self.user.security_profile.save(update_fields=['correo_verificado'])
        self.funcionario = Funcionario.objects.create(
            nombre='Funcionario Cartas',
            cargo='Profesional',
            cuenta=self.user,
            delegacion=self.territorio,
        )
        self.client.force_login(self.user)

    def _datos_carta(self, **overrides):
        datos = {
            'fecha_recepcion': timezone.localdate().isoformat(),
            'remitente': 'Vecino Prueba',
            'fono_contacto': '+56911111111',
            'asunto': 'Solicitud de apoyo',
            'fecha_actividad': '',
            'encargado_seguimiento': '',
            'dirigida_a': 'Alcaldesa',
            'pronunciamiento': '',
            'derivada_a': '',
            'unidad': '',
            'observacion': '',
            'estatus': '',
            'territorio': str(self.territorio.pk),
            'estado': Carta.ESTADO_RECIBIDA,
            'fecha_respuesta': '',
            'responsable': str(self.funcionario.pk),
            'dias_plazo': '15',
            'compromiso': '',
            'confirmar_eliminacion_compromiso_auto': '',
        }
        datos.update(overrides)
        return datos

    def _crear_carta_auto(self, **overrides):
        respuesta = self.client.post(
            reverse('crear_carta'),
            self._datos_carta(**overrides),
        )
        self.assertRedirects(respuesta, reverse('lista_cartas'))
        carta = Carta.objects.get()
        return carta, carta.compromiso

    def test_crea_compromiso_automatico_con_datos_de_carta(self):
        fecha = timezone.localdate()
        carta = Carta(
            fecha_recepcion=fecha,
            remitente='Vecino Ejemplo',
            fono_contacto='+56922222222',
            asunto='Reparación solicitada',
            dias_plazo=10,
            territorio=self.territorio,
            responsable=self.funcionario,
        )

        compromiso = crear_compromiso_automatico(carta, user=self.user)

        self.assertEqual(compromiso.vecino, carta.remitente)
        self.assertEqual(compromiso.telefono, carta.fono_contacto)
        self.assertEqual(compromiso.fecha_solicitud, fecha)
        self.assertEqual(compromiso.fecha_compromiso, fecha + timedelta(days=10))
        self.assertEqual(compromiso.tipo_tubo, 'Cartas')
        self.assertEqual(compromiso.estado, Compromiso.ESTADO_INGRESADO)
        self.assertEqual(compromiso.creado_por, self.user)

    def test_fecha_de_actividad_define_el_vencimiento_automatico(self):
        fecha_actividad = timezone.localdate() + timedelta(days=4)
        carta = Carta(
            fecha_recepcion=timezone.localdate(),
            remitente='Vecino Ejemplo',
            asunto='Actividad programada',
            fecha_actividad=fecha_actividad,
            dias_plazo=10,
            territorio=self.territorio,
            responsable=self.funcionario,
        )

        compromiso = crear_compromiso_automatico(carta, user=self.user)

        self.assertEqual(compromiso.fecha_compromiso, fecha_actividad)

    def test_fecha_recepcion_inicial_y_fecha_objetivo_se_calculan_al_crear(self):
        form = CartaForm()

        self.assertEqual(
            form['fecha_recepcion'].value(),
            timezone.localdate(),
        )
        self.assertEqual(
            form['fecha_respuesta'].value(),
            timezone.localdate() + timedelta(days=15),
        )

    def test_edicion_conserva_fecha_recepcion_y_fecha_objetivo(self):
        fecha_recepcion = timezone.localdate() - timedelta(days=3)
        fecha_objetivo = fecha_recepcion + timedelta(days=12)
        carta = Carta.objects.create(
            fecha_recepcion=fecha_recepcion,
            fecha_respuesta=fecha_objetivo,
            dias_plazo=12,
            remitente='Vecino Ejemplo',
            asunto='Solicitud anterior',
            territorio=self.territorio,
            responsable=self.funcionario,
            compromiso=Compromiso.objects.create(
                vecino='Vecino Ejemplo',
                telefono='',
                territorio=self.territorio,
                descripcion='Compromiso manual',
                fecha_compromiso=fecha_objetivo,
                tipo_tubo='Cartas',
            ),
        )

        form = CartaForm(instance=carta)

        self.assertEqual(form['fecha_recepcion'].value(), fecha_recepcion)
        self.assertEqual(form['fecha_respuesta'].value(), fecha_objetivo)

    def test_editar_fechas_desde_modal_vuelve_al_kanban(self):
        carta, compromiso = self._crear_carta_auto()
        recepcion = timezone.localdate() - timedelta(days=2)
        respuesta = recepcion + timedelta(days=21)
        destino = f"http://testserver{reverse('cartas_kanban')}"
        resultado = self.client.post(
            reverse('editar_carta', args=[carta.pk]),
            self._datos_carta(
                compromiso=str(compromiso.pk), fecha_recepcion=recepcion.isoformat(),
                fecha_respuesta=respuesta.isoformat(), dias_plazo='15',
            ),
            HTTP_REFERER=destino, HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(resultado.status_code, 200)
        self.assertEqual(resultado.json(), {'redirect': destino})
        carta.refresh_from_db()
        compromiso.refresh_from_db()
        self.assertEqual((carta.fecha_recepcion, carta.fecha_respuesta, carta.dias_plazo), (recepcion, respuesta, 21))
        self.assertEqual((compromiso.fecha_solicitud, compromiso.fecha_compromiso), (recepcion, respuesta))

    def test_plazo_y_fecha_objetivo_se_sincronizan_en_ambos_sentidos(self):
        fecha_recepcion = timezone.localdate()
        form_desde_plazo = CartaForm(data=self._datos_carta(
            fecha_recepcion=fecha_recepcion.isoformat(),
            fecha_respuesta=(fecha_recepcion + timedelta(days=15)).isoformat(),
            dias_plazo='20',
            plazo_fuente='dias_plazo',
        ))
        self.assertTrue(form_desde_plazo.is_valid(), form_desde_plazo.errors)
        self.assertEqual(
            form_desde_plazo.cleaned_data['fecha_respuesta'],
            fecha_recepcion + timedelta(days=20),
        )

        form_desde_fecha = CartaForm(data=self._datos_carta(
            fecha_recepcion=fecha_recepcion.isoformat(),
            fecha_respuesta=(fecha_recepcion + timedelta(days=25)).isoformat(),
            dias_plazo='15',
            plazo_fuente='fecha_respuesta',
        ))
        self.assertTrue(form_desde_fecha.is_valid(), form_desde_fecha.errors)
        self.assertEqual(form_desde_fecha.cleaned_data['dias_plazo'], 25)

    def test_cambiar_recepcion_conserva_fecha_objetivo_y_recalcula_plazo(self):
        fecha_recepcion = timezone.localdate()
        fecha_objetivo = fecha_recepcion + timedelta(days=20)
        form = CartaForm(data=self._datos_carta(
            fecha_recepcion=(fecha_recepcion + timedelta(days=3)).isoformat(),
            fecha_respuesta=fecha_objetivo.isoformat(),
            dias_plazo='20',
            plazo_fuente='fecha_respuesta',
        ))

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['fecha_respuesta'], fecha_objetivo)
        self.assertEqual(form.cleaned_data['dias_plazo'], 17)

    def test_rechaza_fecha_objetivo_anterior_a_recepcion(self):
        fecha_recepcion = timezone.localdate()
        form = CartaForm(data=self._datos_carta(
            fecha_recepcion=fecha_recepcion.isoformat(),
            fecha_respuesta=(fecha_recepcion - timedelta(days=1)).isoformat(),
            dias_plazo='15',
            plazo_fuente='fecha_respuesta',
        ))

        self.assertFalse(form.is_valid())
        self.assertIn('fecha_respuesta', form.errors)

    def test_carta_sin_compromiso_elegido_crea_asociacion_unica(self):
        carta, compromiso = self._crear_carta_auto()

        self.assertEqual(Carta.objects.count(), 1)
        self.assertEqual(compromiso.carta, carta)
        self.assertTrue(carta.compromiso_creado_automaticamente)

    def test_numero_es_id_y_no_se_puede_editar_desde_el_formulario(self):
        carta, compromiso = self._crear_carta_auto()
        form = CartaForm(instance=carta)

        self.assertNotIn('numero', form.fields)
        self.assertNotIn('id', form.fields)

        respuesta = self.client.post(
            reverse('editar_carta', args=[carta.pk]),
            self._datos_carta(id='999999', compromiso=str(compromiso.pk)),
        )

        self.assertRedirects(respuesta, reverse('lista_cartas'))
        self.assertTrue(Carta.objects.filter(pk=carta.pk).exists())
        self.assertFalse(Carta.objects.filter(pk=999999).exists())

    def test_no_permite_reutilizar_compromiso_asociado(self):
        _, compromiso = self._crear_carta_auto()
        respuesta = self.client.post(
            reverse('crear_carta'),
            self._datos_carta(compromiso=str(compromiso.pk)),
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(Carta.objects.count(), 1)
        self.assertIn('compromiso', respuesta.context['form'].errors)

    def test_no_permite_asociar_compromiso_de_otro_territorio(self):
        otro_territorio = Delegacion.objects.create(
            nombre='Otro Territorio',
            encargado='Beto Prueba',
            direccion='Calle Prueba 2',
            tipo=Delegacion.TIPO_URBANA,
        )
        compromiso = Compromiso.objects.create(
            vecino='Otro Vecino',
            telefono='',
            territorio=otro_territorio,
            descripcion='Compromiso de otro territorio',
            fecha_compromiso=timezone.localdate() + timedelta(days=8),
            tipo_tubo='Cartas',
        )

        respuesta = self.client.post(
            reverse('crear_carta'),
            self._datos_carta(compromiso=str(compromiso.pk)),
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(Carta.objects.count(), 0)
        self.assertIn('compromiso', respuesta.context['form'].errors)

    def test_territorio_se_deriva_del_responsable_y_no_del_post(self):
        otro_territorio = Delegacion.objects.create(
            nombre='Territorio Responsable',
            encargado='Beto Prueba',
            direccion='Calle Prueba 2',
            tipo=Delegacion.TIPO_URBANA,
        )
        otro_funcionario = Funcionario.objects.create(
            nombre='Funcionario Otro Territorio',
            cargo='Profesional',
            delegacion=otro_territorio,
        )

        respuesta = self.client.post(
            reverse('crear_carta'),
            self._datos_carta(
                responsable=str(otro_funcionario.pk),
                territorio=str(self.territorio.pk),
            ),
        )

        self.assertRedirects(respuesta, reverse('lista_cartas'))
        carta = Carta.objects.get()
        self.assertEqual(carta.territorio_id, otro_territorio.pk)
        self.assertEqual(carta.compromiso.territorio_id, otro_territorio.pk)

    def test_editar_carta_sin_responsable_es_invalido(self):
        carta, _ = self._crear_carta_auto()
        respuesta = self.client.post(
            reverse('editar_carta', args=[carta.pk]),
            self._datos_carta(responsable=''),
        )

        self.assertEqual(respuesta.status_code, 200)
        carta.refresh_from_db()
        self.assertEqual(carta.responsable_id, self.funcionario.pk)
        self.assertIn('responsable', respuesta.context['form'].errors)

    def test_cambiar_compromiso_automatico_exige_confirmacion_y_luego_lo_elimina(self):
        carta, compromiso_auto = self._crear_carta_auto()
        compromiso_manual = Compromiso.objects.create(
            vecino='Otro Vecino',
            telefono='',
            territorio=self.territorio,
            descripcion='Compromiso manual',
            fecha_compromiso=timezone.localdate() + timedelta(days=8),
            tipo_tubo='Cartas',
        )
        url = reverse('editar_carta', args=[carta.pk])

        respuesta_sin_confirmar = self.client.post(
            url,
            self._datos_carta(compromiso=str(compromiso_manual.pk)),
        )

        self.assertEqual(respuesta_sin_confirmar.status_code, 200)
        carta.refresh_from_db()
        self.assertEqual(carta.compromiso_id, compromiso_auto.pk)
        self.assertTrue(Compromiso.objects.filter(pk=compromiso_auto.pk).exists())
        self.assertContains(
            respuesta_sin_confirmar,
            'Confirma en SweetAlert2 el cambio',
        )

        respuesta_confirmada = self.client.post(
            url,
            self._datos_carta(
                compromiso=str(compromiso_manual.pk),
                confirmar_eliminacion_compromiso_auto='1',
            ),
        )

        self.assertRedirects(respuesta_confirmada, reverse('lista_cartas'))
        carta.refresh_from_db()
        self.assertEqual(carta.compromiso_id, compromiso_manual.pk)
        self.assertFalse(carta.compromiso_creado_automaticamente)
        self.assertFalse(Compromiso.objects.filter(pk=compromiso_auto.pk).exists())

    def test_marcar_respondida_no_sobrescribe_fecha_objetivo(self):
        carta, _ = self._crear_carta_auto()
        fecha_objetivo = carta.fecha_respuesta

        respuesta = self.client.post(
            reverse('cambiar_estado_carta', args=[carta.pk]),
            {'estado': Carta.ESTADO_RESPONDIDA},
        )

        self.assertEqual(respuesta.status_code, 200)
        carta.refresh_from_db()
        self.assertEqual(carta.estado, Carta.ESTADO_RESPONDIDA)
        self.assertEqual(carta.fecha_respuesta, fecha_objetivo)

    def test_dependencias_activas_impiden_reemplazo_y_revierten_la_carta(self):
        funcionario = self.funcionario
        carta, compromiso_auto = self._crear_carta_auto(responsable=str(funcionario.pk))
        Actividad.objects.create(
            cuenta=self.user,
            funcionario=funcionario,
            descripcion='Seguimiento de prueba',
            contacto='Vecino Prueba',
            telefono='',
            compromiso=compromiso_auto,
        )
        Evidencia.objects.create(
            titulo='Evidencia Prueba',
            responsable='Ana Funcionaria',
            delegacion=self.territorio,
            imagen='evidencias/prueba.jpg',
            compromiso=compromiso_auto,
        )
        compromiso_manual = Compromiso.objects.create(
            vecino='Otro Vecino',
            telefono='',
            territorio=self.territorio,
            descripcion='Compromiso manual',
            fecha_compromiso=timezone.localdate() + timedelta(days=8),
            tipo_tubo='Cartas',
        )

        respuesta = self.client.post(
            reverse('editar_carta', args=[carta.pk]),
            self._datos_carta(
                responsable=str(funcionario.pk),
                compromiso=str(compromiso_manual.pk),
                confirmar_eliminacion_compromiso_auto='1',
            ),
        )

        self.assertEqual(respuesta.status_code, 200)
        carta.refresh_from_db()
        self.assertEqual(carta.compromiso_id, compromiso_auto.pk)
        self.assertTrue(Compromiso.objects.filter(pk=compromiso_auto.pk).exists())
        self.assertTrue(Actividad.objects.filter(compromiso=compromiso_auto).exists())
        self.assertTrue(Evidencia.objects.filter(compromiso=compromiso_auto).exists())
        self.assertIn('compromiso', respuesta.context['form'].non_field_errors()[0].lower())

    def test_cambio_de_contexto_auto_se_sincroniza_si_no_hay_historial(self):
        carta, compromiso = self._crear_carta_auto()
        otro_territorio = Delegacion.objects.create(
            nombre='Delegación Destino',
            encargado='Beto Prueba',
            direccion='Calle Prueba 3',
            tipo=Delegacion.TIPO_URBANA,
        )
        otro_funcionario = Funcionario.objects.create(
            nombre='Funcionario Destino',
            cargo='Profesional',
            cuenta=self.user,
            delegacion=otro_territorio,
        )
        nueva_recepcion = timezone.localdate() - timedelta(days=2)
        fecha_objetivo = nueva_recepcion + timedelta(days=10)

        respuesta = self.client.post(
            reverse('editar_carta', args=[carta.pk]),
            self._datos_carta(
                responsable=str(otro_funcionario.pk),
                territorio=str(self.territorio.pk),
                compromiso=str(compromiso.pk),
                fecha_recepcion=nueva_recepcion.isoformat(),
                fecha_respuesta=fecha_objetivo.isoformat(),
                dias_plazo='10',
                plazo_fuente='fecha_respuesta',
            ),
        )

        self.assertRedirects(respuesta, reverse('lista_cartas'))
        carta.refresh_from_db()
        compromiso.refresh_from_db()
        self.assertEqual(carta.territorio_id, otro_territorio.pk)
        self.assertEqual(compromiso.territorio_id, otro_territorio.pk)
        self.assertEqual(compromiso.responsable_id, self.user.pk)
        self.assertEqual(compromiso.fecha_solicitud, nueva_recepcion)
        self.assertEqual(compromiso.fecha_compromiso, fecha_objetivo)

    def test_cambio_de_contexto_auto_con_historial_se_bloquea(self):
        carta, compromiso = self._crear_carta_auto()
        Actividad.objects.create(
            cuenta=self.user,
            funcionario=self.funcionario,
            descripcion='Seguimiento de prueba',
            contacto='Vecino Prueba',
            telefono='',
            compromiso=compromiso,
        )
        otro_territorio = Delegacion.objects.create(
            nombre='Delegación Bloqueada',
            encargado='Beto Prueba',
            direccion='Calle Prueba 4',
            tipo=Delegacion.TIPO_URBANA,
        )
        otro_funcionario = Funcionario.objects.create(
            nombre='Funcionario Bloqueado',
            cargo='Profesional',
            delegacion=otro_territorio,
        )

        respuesta = self.client.post(
            reverse('editar_carta', args=[carta.pk]),
            self._datos_carta(
                responsable=str(otro_funcionario.pk),
                compromiso=str(compromiso.pk),
            ),
        )

        self.assertEqual(respuesta.status_code, 200)
        carta.refresh_from_db()
        compromiso.refresh_from_db()
        self.assertEqual(carta.territorio_id, self.territorio.pk)
        self.assertEqual(carta.responsable_id, self.funcionario.pk)
        self.assertEqual(compromiso.territorio_id, self.territorio.pk)
        self.assertTrue(Actividad.objects.filter(compromiso=compromiso).exists())
        self.assertTrue(respuesta.context['form'].non_field_errors())

    def test_eliminar_carta_auto_elimina_compromiso_y_manual_lo_conserva(self):
        carta_auto, compromiso_auto = self._crear_carta_auto()
        self.client.post(reverse('eliminar_carta', args=[carta_auto.pk]))
        self.assertFalse(Compromiso.objects.filter(pk=compromiso_auto.pk).exists())

        compromiso_manual = Compromiso.objects.create(
            vecino='Vecino Manual',
            telefono='',
            territorio=self.territorio,
            descripcion='Compromiso manual',
            fecha_compromiso=timezone.localdate() + timedelta(days=3),
            tipo_tubo='Cartas',
        )
        respuesta = self.client.post(
            reverse('crear_carta'),
            self._datos_carta(compromiso=str(compromiso_manual.pk)),
        )
        self.assertRedirects(respuesta, reverse('lista_cartas'))
        carta_manual = Carta.objects.get()

        self.client.post(reverse('eliminar_carta', args=[carta_manual.pk]))
        self.assertTrue(Compromiso.objects.filter(pk=compromiso_manual.pk).exists())

    def test_limpieza_histórica_solo_elimina_cartas_con_apply(self):
        carta, compromiso = self._crear_carta_auto()

        call_command('limpiar_cartas_legacy')
        self.assertTrue(Carta.objects.filter(pk=carta.pk).exists())
        self.assertTrue(Compromiso.objects.filter(pk=compromiso.pk).exists())

        call_command('limpiar_cartas_legacy', apply=True)
        self.assertFalse(Carta.objects.filter(pk=carta.pk).exists())
        self.assertTrue(Compromiso.objects.filter(pk=compromiso.pk).exists())

    def test_rechaza_adjunto_no_permitido(self):
        form = CartaForm(
            data=self._datos_carta(),
            files={'archivo': SimpleUploadedFile('malware.exe', b'MZ')},
        )
        self.assertFalse(form.is_valid())
        self.assertIn('archivo', form.errors)

    def test_rechaza_adjunto_mayor_a_10_mb(self):
        contenido = b'%PDF-1.4\n' + b'0' * (10 * 1024 * 1024)
        form = CartaForm(
            data=self._datos_carta(),
            files={'archivo': SimpleUploadedFile('grande.pdf', contenido)},
        )
        self.assertFalse(form.is_valid())
        self.assertIn('archivo', form.errors)

    def test_acepta_adjunto_pdf_pequeno(self):
        form = CartaForm(
            data=self._datos_carta(),
            files={'archivo': SimpleUploadedFile(
                'carta.pdf',
                b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n',
            )},
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_rechaza_pdf_con_contenido_falso(self):
        form = CartaForm(
            data=self._datos_carta(),
            files={'archivo': SimpleUploadedFile('falso.pdf', b'<html>no es pdf</html>')},
        )
        self.assertFalse(form.is_valid())
        self.assertIn('archivo', form.errors)

    def test_rechaza_imagen_con_contenido_falso(self):
        form = CartaForm(
            data=self._datos_carta(),
            files={'archivo': SimpleUploadedFile('falso.png', b'no soy una imagen')},
        )
        self.assertFalse(form.is_valid())
        self.assertIn('archivo', form.errors)

    def test_acepta_png_valido(self):
        from io import BytesIO

        from PIL import Image

        buffer = BytesIO()
        Image.new('RGB', (2, 2), color='red').save(buffer, format='PNG')
        form = CartaForm(
            data=self._datos_carta(),
            files={'archivo': SimpleUploadedFile(
                'imagen.png', buffer.getvalue(), content_type='image/png',
            )},
        )
        self.assertTrue(form.is_valid(), form.errors)
