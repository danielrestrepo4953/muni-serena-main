from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from ActividadesApp.models import Actividad, EvidenciaActividad
from catalogosApp.models import AreaApoyo
from configurarMetasApp.models import ItemMeta, Periodo
from ficha_desempeno.models import Funcionario, ItemDesempeno
from gestorPeriodosApp.models import InstanciaProgramacion, ProgramacionPeriodo
from evidenciasApp.models import Evidencia
from gestion_institucional.models import Delegacion
from .forms import CompromisoForm
from .models import Compromiso, CompromisoAvance
from vecinosApp.models import Vecino
from atencion_social.models import CasoSocial
from rolCRUDApp.models import UserRole, permiso, rol

User = get_user_model()


class CompromisoFormValidationTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Centro',
            encargado='María Soto',
            direccion='Calle Central 100',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.responsable = User.objects.create_user(
            username='pedrorojas', email='pedro@example.org',
            password='Municipal@2026Segura', first_name='Pedro', last_name='Rojas',
        )
        self.responsable.security_profile.delegacion = self.delegacion
        self.responsable.security_profile.save(update_fields=['delegacion'])

    def _datos(self, **overrides):
        datos = {
            'vecino': 'Juan Pérez',
            'telefono': '+56912345678',
            'territorio': self.delegacion.pk,
            'descripcion': 'Reparación de luminaria en la plaza del barrio.',
            'fecha_compromiso': (timezone.localdate() + timedelta(days=5)).isoformat(),
            'responsable': self.responsable.pk,
        }
        datos.update(overrides)
        return datos

    def test_form_valido(self):
        form = CompromisoForm(data=self._datos())
        self.assertTrue(form.is_valid(), form.errors)

    def test_telefono_no_es_editable(self):
        form = CompromisoForm(data=self._datos())

        self.assertIn('readonly', form['telefono'].field.widget.attrs)
        self.assertIn('readonly', str(form['telefono']))

    def test_creacion_manual_guarda_al_creador_separado_del_responsable(self):
        creador = User.objects.create_superuser(
            username='creadorcompromiso', email='creadorcompromiso@example.org',
            password='Municipal@2026Segura',
        )
        creador.security_profile.correo_verificado = True
        creador.security_profile.save(update_fields=['correo_verificado'])
        self.client.force_login(creador)

        respuesta = self.client.post(reverse('crear_compromiso'), self._datos(), secure=True)

        self.assertEqual(respuesta.status_code, 302)
        compromiso = Compromiso.objects.get(vecino='Juan Pérez')
        self.assertEqual(compromiso.creado_por, creador)
        self.assertEqual(compromiso.responsable, self.responsable)

    def test_responsable_requiere_misma_delegacion_o_vista_global(self):
        admin = User.objects.create_superuser('responsable-global', 'responsable-global@example.org')
        ajeno = User.objects.create_user('responsable-ajeno')
        otra = Delegacion.objects.create(nombre='Otro territorio', direccion='Calle Sur')
        ajeno.security_profile.delegacion = otra
        ajeno.security_profile.save(update_fields=['delegacion'])
        form = CompromisoForm(data=self._datos(responsable=ajeno.pk), user=admin)
        self.assertFalse(form.is_valid())
        self.assertIn('responsable', form.errors)
        form = CompromisoForm(data=self._datos(responsable=admin.pk), user=admin)
        self.assertTrue(form.is_valid(), form.errors)

    def test_rechaza_nombre_con_numeros(self):
        form = CompromisoForm(data=self._datos(vecino='Juan 123'))
        self.assertFalse(form.is_valid())
        self.assertIn('vecino', form.errors)

    def test_acepta_telefono_de_contacto_sin_formato_movil(self):
        form = CompromisoForm(data=self._datos(telefono='12345678'))
        self.assertTrue(form.is_valid())
        self.assertNotIn('telefono', form.errors)

    def test_rechaza_fecha_con_menos_de_tres_dias(self):
        form = CompromisoForm(data=self._datos(
            fecha_compromiso=(timezone.localdate() + timedelta(days=2)).isoformat(),
        ))
        self.assertFalse(form.is_valid())
        self.assertIn('fecha_compromiso', form.errors)

    def test_acepta_fecha_con_tres_dias_o_mas(self):
        form = CompromisoForm(data=self._datos(
            fecha_compromiso=(timezone.localdate() + timedelta(days=3)).isoformat(),
        ))
        self.assertTrue(form.is_valid(), form.errors)

    def test_rechaza_caso_social_y_actividad_origen_a_la_vez(self):
        caso = CasoSocial.objects.create(
            rut_vecino='11.111.111-1', nombre_vecino='Ana Caso', direccion='Calle 9', telefono='+56912345678',
            delegacion=self.delegacion,
        )
        actividad = Actividad.objects.create(
            cuenta=self.responsable, funcionario=Funcionario.objects.create(
                nombre='Funcionario prueba', cargo='Funcionario', cuenta=self.responsable, delegacion=self.delegacion,
            ), fecha=timezone.localdate(), descripcion='Actividad de prueba', contacto='Ana Caso', telefono='+56912345678',
            item=None, cantidad=1, estado=Actividad.ESTADO_CORRECCION,
        )

        form = CompromisoForm(data={
            **self._datos(),
            'caso_social': caso.pk,
            'actividad_origen': actividad.pk,
        })

        self.assertFalse(form.is_valid())
        self.assertIn('actividad_origen', form.errors)
        self.assertIn('caso_social', form.errors)

    def test_caso_social_reemplaza_vecino_y_telefono(self):
        caso = CasoSocial.objects.create(
            rut_vecino='11.111.111-1', nombre_vecino='Ana Caso', direccion='Calle 9', telefono='+56922223333',
            delegacion=self.delegacion,
        )
        form = CompromisoForm(data={
            **self._datos(vecino='Nombre distinto', telefono='+56912345678'),
            'caso_social': caso.pk,
        })

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['vecino'], caso.nombre_vecino)
        self.assertEqual(form.cleaned_data['telefono'], caso.telefono)

    def test_area_apoyo_se_limita_a_delegacion_y_se_valida_en_post(self):
        otra_delegacion = Delegacion.objects.create(
            nombre='Delegación Área Otra', encargado='Ana Otra', direccion='Calle Otra 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        usuario_local = User.objects.create_user(
            username='usuarioarealocal', email='usuarioarealocal@example.org',
            password='Municipal@2026Segura',
        )
        usuario_local.security_profile.delegacion = self.delegacion
        usuario_local.security_profile.save(update_fields=['delegacion'])
        usuario_externo = User.objects.create_user(
            username='usuarioareaexterno', email='usuarioareaexterno@example.org',
            password='Municipal@2026Segura',
        )
        usuario_externo.security_profile.delegacion = otra_delegacion
        usuario_externo.security_profile.save(update_fields=['delegacion'])
        area_local = AreaApoyo.objects.create(nombre='Área local')
        area_local.usuarios.add(usuario_local)
        area_externa = AreaApoyo.objects.create(nombre='Área externa')
        area_externa.usuarios.add(usuario_externo)

        formulario_inicial = CompromisoForm(
            delegacion_fija=self.delegacion,
            restringir=True,
            user=self.responsable,
        )
        formulario_valido = CompromisoForm(
            data=self._datos(area_apoyo=area_local.pk),
            delegacion_fija=self.delegacion,
            restringir=True,
            user=self.responsable,
        )
        formulario_invalido = CompromisoForm(
            data=self._datos(area_apoyo=area_externa.pk),
            delegacion_fija=self.delegacion,
            restringir=True,
            user=self.responsable,
        )

        self.assertSetEqual(
            set(formulario_inicial.fields['area_apoyo'].queryset.values_list('pk', flat=True)),
            {area_local.pk},
        )
        self.assertTrue(formulario_valido.is_valid(), formulario_valido.errors)
        self.assertFalse(formulario_invalido.is_valid())
        self.assertIn('area_apoyo', formulario_invalido.errors)

    def test_administrador_puede_seleccionar_area_de_la_delegacion_elegida(self):
        otra_delegacion = Delegacion.objects.create(
            nombre='Delegación Área Admin', encargado='Juan Admin', direccion='Calle Admin 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        usuario_area = User.objects.create_user(
            username='usuarioareadmin', email='usuarioareadmin@example.org',
            password='Municipal@2026Segura',
        )
        usuario_area.security_profile.delegacion = otra_delegacion
        usuario_area.security_profile.save(update_fields=['delegacion'])
        area = AreaApoyo.objects.create(nombre='Área delegación admin')
        area.usuarios.add(usuario_area)
        administrador = User.objects.create_superuser(
            username='adminareasform', email='adminareasform@example.org',
            password='Municipal@2026Segura',
        )

        formulario = CompromisoForm(
            data=self._datos(
                territorio=otra_delegacion.pk,
                responsable=administrador.pk,
                area_apoyo=area.pk,
            ),
            user=administrador,
        )

        self.assertTrue(formulario.is_valid(), formulario.errors)
        self.assertEqual(formulario.cleaned_data['area_apoyo'], area)

    def test_casos_sociales_se_limita_a_delegacion_del_compromiso(self):
        otra_delegacion = Delegacion.objects.create(
            nombre='Delegación Oriente', encargado='Juan Soto', direccion='Calle Oriente 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        caso_local = CasoSocial.objects.create(
            rut_vecino='11.111.111-1', nombre_vecino='Caso Local', direccion='Calle 1',
            telefono='+56922223333', delegacion=self.delegacion,
        )
        caso_externo = CasoSocial.objects.create(
            rut_vecino='22.222.222-2', nombre_vecino='Caso Externo', direccion='Calle 2',
            telefono='+56944445555', delegacion=otra_delegacion,
        )

        form = CompromisoForm(
            data={**self._datos(caso_social=caso_externo.pk)},
            delegacion_fija=self.delegacion,
            restringir=True,
            user=self.responsable,
        )
        formulario_inicial = CompromisoForm(
            delegacion_fija=self.delegacion,
            restringir=True,
            user=self.responsable,
        )

        self.assertFalse(form.is_valid())
        self.assertIn('caso_social', form.errors)
        self.assertSetEqual(
            set(formulario_inicial.fields['caso_social'].queryset.values_list('pk', flat=True)),
            {caso_local.pk},
        )

    def test_delegado_puede_asociar_caso_social_a_otro_responsable(self):
        delegado = User.objects.create_user(
            username='delegado', email='delegado@example.org', password='Municipal@2026Segura',
        )
        delegado.security_profile.delegacion = self.delegacion
        delegado.security_profile.save(update_fields=['delegacion'])
        UserRole.objects.create(
            user=delegado,
            rol=rol.objects.create(
                nombre='Delegado con reasignación social', descripcion='Puede asignar compromisos',
                reasigna_compromisos=True,
            ),
        )
        responsable = User.objects.create_user(
            username='responsablecaso', email='responsablecaso@example.org',
            password='Municipal@2026Segura',
        )
        responsable.security_profile.delegacion = self.delegacion
        responsable.security_profile.save(update_fields=['delegacion'])
        caso = CasoSocial.objects.create(
            rut_vecino='33.333.333-3', nombre_vecino='Vecino Atención', direccion='Calle 3',
            telefono='+56966667777', delegacion=self.delegacion,
        )

        form = CompromisoForm(
            data={**self._datos(responsable=responsable.pk, caso_social=caso.pk)},
            delegacion_fija=self.delegacion,
            restringir=True,
            user=delegado,
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['responsable'], responsable)
        self.assertEqual(form.cleaned_data['caso_social'], caso)

    def test_actividad_origen_sigue_al_responsable_seleccionado(self):
        delegada = User.objects.create_user(
            username='delegada', email='delegada@example.org', password='Municipal@2026Segura',
        )
        delegada.security_profile.delegacion = self.delegacion
        delegada.security_profile.save(update_fields=['delegacion'])
        rol_delegado = rol.objects.create(
            nombre='Delegado con reasignación', descripcion='Puede asignar compromisos',
            reasigna_compromisos=True,
        )
        UserRole.objects.create(user=delegada, rol=rol_delegado)
        responsable = User.objects.create_user(
            username='responsable2', email='responsable2@example.org', password='Municipal@2026Segura',
        )
        responsable.security_profile.delegacion = self.delegacion
        responsable.security_profile.save(update_fields=['delegacion'])
        funcionario = Funcionario.objects.create(
            nombre='Responsable Dos', cargo='Funcionario', cuenta=responsable, delegacion=self.delegacion,
        )
        actividad = Actividad.objects.create(
            cuenta=responsable, funcionario=funcionario, fecha=timezone.localdate(),
            descripcion='Visita realizada con seguimiento al vecino del sector sur.',
            contacto='Vecino Actividad Dos', telefono='+56933334444', item=None, cantidad=1,
        )
        otra_actividad = Actividad.objects.create(
            cuenta=self.responsable,
            funcionario=Funcionario.objects.create(
                nombre='Responsable Uno', cargo='Funcionario', cuenta=self.responsable,
                delegacion=self.delegacion,
            ),
            fecha=timezone.localdate(), descripcion='Otra visita realizada con seguimiento al vecino.',
            contacto='Otro Vecino', telefono='+56955556666', item=None, cantidad=1,
        )

        formulario = CompromisoForm(
            data={**self._datos(responsable=responsable.pk, actividad_origen=actividad.pk)},
            delegacion_fija=self.delegacion,
            restringir=True,
            user=delegada,
        )
        formulario_inicial = CompromisoForm(
            delegacion_fija=self.delegacion,
            restringir=True,
            user=delegada,
        )

        self.assertTrue(formulario.is_valid(), formulario.errors)
        self.assertEqual(formulario.cleaned_data['actividad_origen'], actividad)
        self.assertSetEqual(
            set(formulario_inicial.fields['actividad_origen'].queryset.values_list('pk', flat=True)),
            {actividad.pk, otra_actividad.pk},
        )

        actividad_ajena = CompromisoForm(
            data={**self._datos(responsable=responsable.pk, actividad_origen=otra_actividad.pk)},
            delegacion_fija=self.delegacion,
            restringir=True,
            user=delegada,
        )
        self.assertFalse(actividad_ajena.is_valid())
        self.assertIn('actividad_origen', actividad_ajena.errors)

    def test_actividad_origen_reemplaza_vecino_y_telefono(self):
        funcionario = Funcionario.objects.create(
            nombre='Funcionario prueba', cargo='Funcionario', cuenta=self.responsable, delegacion=self.delegacion,
        )
        actividad = Actividad.objects.create(
            cuenta=self.responsable, funcionario=funcionario, fecha=timezone.localdate(),
            descripcion='Visita de seguimiento al vecino en el sector norte.', contacto='Luis Actividad',
            telefono='+56933334444', item=None, cantidad=1, estado=Actividad.ESTADO_CORRECCION,
        )
        form = CompromisoForm(data={
            **self._datos(vecino='Nombre distinto', telefono='+56912345678'),
            'actividad_origen': actividad.pk,
        })

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['vecino'], actividad.contacto)
        self.assertEqual(form.cleaned_data['telefono'], actividad.telefono)

    def test_autocompleta_telefono_al_elegir_vecino_registrado(self):
        vecino = Vecino.objects.create(
            nombre='Vecino Registrado', rut='12.345.678-9', direccion='Calle 123', telefono='+56998765432',
            territorio=self.delegacion, tipo_gestion=Vecino.TIPO_SOLICITUD,
        )

        form = CompromisoForm(data={
            'vecino_registrado': vecino.pk,
            'fecha_compromiso': (timezone.localdate() + timedelta(days=5)).isoformat(),
            'responsable': self.responsable.pk,
            'territorio': self.delegacion.pk,
            'descripcion': 'Reparación de luminaria en la plaza del barrio.',
        })

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['vecino'], vecino.nombre)
        self.assertEqual(form.cleaned_data['telefono'], vecino.telefono)

    def test_restringe_responsable_al_usuario_actual(self):
        otro = User.objects.create_user(
            username='otrodueno', email='otro@example.org', password='Municipal@2026Segura',
            first_name='Otro', last_name='Usuario',
        )
        form = CompromisoForm(
            data={
                'vecino': 'Usuario actual',
                'telefono': '+56911112222',
                'territorio': self.delegacion.pk,
                'descripcion': 'Reparación del alumbrado público en la avenida central.',
                'fecha_compromiso': (timezone.localdate() + timedelta(days=5)).isoformat(),
                'responsable': otro.pk,
            },
            delegacion_fija=self.delegacion,
            restringir=True,
            user=self.responsable,
        )

        self.assertEqual(list(form.fields['responsable'].queryset.values_list('pk', flat=True)), [self.responsable.pk])
        self.assertEqual(form.fields['responsable'].initial, self.responsable)


class TuboTableroSinResponsableTests(TestCase):
    def test_kanban_renderiza_compromiso_sin_responsable(self):
        delegacion = Delegacion.objects.create(
            nombre='Delegación Kanban', encargado='Ana A', direccion='Calle 1', tipo=Delegacion.TIPO_URBANA,
        )
        usuario = User.objects.create_superuser(
            username='kadmin', email='kadmin@example.org', password='Municipal@2026Segura',
        )
        usuario.security_profile.correo_verificado = True
        usuario.security_profile.save(update_fields=['correo_verificado'])
        Compromiso.objects.create(
            vecino='Vecino Sin Responsable', telefono='+56912345678', territorio=delegacion,
            descripcion='Requerimiento sin responsable asignado', responsable=None,
            fecha_compromiso=timezone.localdate() + timedelta(days=5),
        )
        self.client.force_login(usuario)
        respuesta = self.client.get(reverse('tubo_tablero'), secure=True)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'No asignado')
        self.assertContains(respuesta, 'class="modal-dialog modal-xl modal-dialog-scrollable"')
        self.assertContains(respuesta, 'class="compromiso-form-grid"')
        modal_crear = respuesta.content.index(b'<div class="modal fade modal-compromiso" id="modalCrear"')
        self.assertGreater(modal_crear, respuesta.content.index(b'</main>'))
        self.assertGreater(modal_crear, respuesta.content.index(b'</footer>'))
        self.assertContains(respuesta, 'vecinoSelect.addEventListener')
        self.assertContains(respuesta, 'id="id_vecino"')
        self.assertContains(respuesta, 'readonly')
        self.assertContains(respuesta, 'filtrarOpciones')
        self.assertContains(respuesta, 'data-source-responsable')
        respuesta_tabla = self.client.get(reverse('tubo_tablero'), {'vista': 'tabla'}, secure=True)
        self.assertEqual(respuesta_tabla.status_code, 200)
        self.assertContains(respuesta_tabla, 'filtrarOpciones')
        self.assertContains(respuesta_tabla, 'data-modal-abierto="false"')
        modal_tabla = respuesta_tabla.content.index(
            b'<div class="modal fade modal-compromiso" id="modalCrear"',
        )
        self.assertGreater(modal_tabla, respuesta_tabla.content.index(b'</main>'))
        self.assertGreater(modal_tabla, respuesta_tabla.content.index(b'</footer>'))
        self.assertContains(respuesta_tabla, 'class="modal-dialog modal-xl modal-dialog-scrollable"')
        self.assertContains(respuesta, 'name="area_apoyo"')
        self.assertContains(respuesta, 'filtroDelegacionInicializado')


class CompromisosVencimientoTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación vencimientos',
            encargado='Ana Vencimientos',
            direccion='Calle Vencimientos 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.admin = User.objects.create_superuser(
            username='adminvencimientos',
            email='adminvencimientos@example.org',
            password='Municipal@2026Segura',
        )
        self.admin.security_profile.correo_verificado = True
        self.admin.security_profile.save(update_fields=['correo_verificado'])
        self.client.force_login(self.admin)
        self.hoy = timezone.localdate()

    def _crear(self, folio, fecha, estado=Compromiso.ESTADO_PENDIENTE):
        return Compromiso.objects.create(
            vecino=f'Vecino {folio}',
            telefono='+56912345678',
            territorio=self.delegacion,
            descripcion=f'Compromiso de prueba {folio}',
            fecha_compromiso=fecha,
            estado=estado,
        )

    def test_listas_de_vencimientos_son_exclusivas_y_cerradas_inicialmente(self):
        vencido = self._crear('Vencido', self.hoy - timedelta(days=1), Compromiso.ESTADO_EN_PROCESO)
        vence_hoy = self._crear('Hoy', self.hoy)
        vence_en_siete = self._crear('Siete días', self.hoy + timedelta(days=7))
        fuera_de_ventana = self._crear('Fuera de ventana', self.hoy + timedelta(days=8))
        realizado_vencido = self._crear(
            'Realizado', self.hoy - timedelta(days=2), Compromiso.ESTADO_REALIZADO,
        )

        respuesta = self.client.get(reverse('tubo_tablero'), secure=True)

        self.assertEqual(respuesta.status_code, 200)
        proximos_ids = {item.pk for item in respuesta.context['proximos_a_vencer']}
        vencidos_ids = {item.pk for item in respuesta.context['vencidos']}
        self.assertSetEqual(proximos_ids, {vence_hoy.pk, vence_en_siete.pk})
        self.assertSetEqual(vencidos_ids, {vencido.pk})
        self.assertFalse(proximos_ids & vencidos_ids)
        self.assertNotIn(realizado_vencido.pk, proximos_ids | vencidos_ids)
        self.assertNotIn(fuera_de_ventana.pk, proximos_ids | vencidos_ids)
        self.assertContains(respuesta, 'Compromisos próximos a vencer · 2')
        self.assertContains(respuesta, 'Compromisos vencidos · 1')
        self.assertContains(respuesta, 'aria-expanded="false"')
        self.assertNotContains(respuesta, 'id="lista-proximos-vencer" class="accordion-collapse collapse show"')

    def test_busca_compromiso_por_folio_completo(self):
        objetivo = self._crear('Objetivo', self.hoy + timedelta(days=5))
        self._crear('Otro', self.hoy + timedelta(days=6))

        respuesta = self.client.get(
            reverse('tubo_tablero'), {'q': f'COMP-{objetivo.pk}'}, secure=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual([c.pk for c in respuesta.context['compromisos']], [objetivo.pk])

    def test_fragmento_agenda_filtra_sin_renderizar_la_pagina_completa(self):
        objetivo = self._crear('Compromiso del fragmento', self.hoy + timedelta(days=5))
        self._crear('Otro compromiso', self.hoy + timedelta(days=6))

        for vista in ('kanban', 'tabla'):
            with self.subTest(vista=vista):
                respuesta = self.client.get(reverse('tubo_tablero'), {
                    'vista': vista, 'q': f'COMP-{objetivo.pk}', 'agenda_fragmento': '1',
                }, secure=True, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
                self.assertContains(respuesta, 'id="agenda-resultados"')
                self.assertNotContains(respuesta, 'id="sgr-contenido"')
                self.assertContains(respuesta, 'Compromiso del fragmento')
                self.assertNotContains(respuesta, 'Otro compromiso')

    def test_los_enlaces_del_fragmento_no_navegan_a_html_parcial(self):
        objetivo = self._crear('Compromiso destacado', self.hoy + timedelta(days=1))
        url = reverse('tubo_tablero')
        respuesta = self.client.get(url, {'agenda_fragmento': '1', 'estado': 'Pendiente',
                                          'compromiso': objetivo.pk},
                                     secure=True, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        for enlace in (respuesta.context['filtros_estado']['ingresado']['url'],
                       respuesta.context['url_sin_compromiso']):
            self.assertNotIn('fragmento=', enlace)
            destino = self.client.get(url + enlace if enlace.startswith('?') else enlace, secure=True)
            self.assertContains(destino, 'id="sgr-contenido"')
        directo = self.client.get(url, {'fragmento': '1', 'compromiso': objetivo.pk}, secure=True)
        self.assertRedirects(directo, f'{url}?compromiso={objetivo.pk}', target_status_code=200)

    def test_filtro_vence_vencidos_muestra_solo_vencidos(self):
        vencido = self._crear('Vencido', self.hoy - timedelta(days=1))
        self._crear('Futuro', self.hoy + timedelta(days=5))

        respuesta = self.client.get(
            reverse('tubo_tablero'), {'vence': 'vencidos'}, secure=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual({c.pk for c in respuesta.context['compromisos']}, {vencido.pk})
        self.assertTrue(respuesta.context['vence_activo'])

    def test_busqueda_tolera_telefono_legado_en_texto_plano(self):
        objetivo = self._crear('Teléfono legado', self.hoy + timedelta(days=4))
        Compromiso.objects.filter(pk=objetivo.pk).update(telefono='+56911112222')

        respuesta = self.client.get(
            reverse('tubo_tablero'), {'q': 'Teléfono legado'}, secure=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual([c.pk for c in respuesta.context['compromisos']], [objetivo.pk])
        self.assertEqual(
            respuesta.context['compromisos'][0].telefono_visible, '+56911112222',
        )

    def test_busqueda_por_folio_es_exacta(self):
        objetivo = self._crear('Folio exacto', self.hoy + timedelta(days=4))
        self._crear('Otro compromiso', self.hoy + timedelta(days=5))

        respuesta = self.client.get(
            reverse('tubo_tablero'), {'q': f'COMP-{objetivo.pk}'}, secure=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual([c.pk for c in respuesta.context['compromisos']], [objetivo.pk])

    def test_compromiso_destacado_se_expande_al_abrir(self):
        objetivo = self._crear('Compromiso destacado', self.hoy + timedelta(days=4))

        respuesta = self.client.get(
            reverse('tubo_tablero'), {'compromiso': objetivo.pk}, secure=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context['compromiso_destacado_id'], objetivo.pk)
        self.assertContains(respuesta, 'sgr-compromiso-destacado')
        self.assertContains(respuesta, 'RUT del vecino')

    def test_opciones_de_vecino_muestran_el_rut(self):
        from vecinosApp.models import Vecino

        Vecino.objects.create(
            nombre='Ana Registrada', rut='12.345.678-5', direccion='Calle 1',
            telefono='+56911112222', territorio=self.delegacion,
        )

        respuesta = self.client.get(reverse('tubo_tablero'), secure=True)

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Ana Registrada · 12.345.678-5')

    def test_vista_tabla_muestra_las_mismas_listas(self):
        vencido = self._crear('Vencido tabla', self.hoy - timedelta(days=1))
        vence_pronto = self._crear('Pronto tabla', self.hoy + timedelta(days=2))

        respuesta = self.client.get(reverse('tubo_tablero'), {'vista': 'tabla'}, secure=True)

        self.assertEqual(respuesta.status_code, 200)
        self.assertSetEqual(
            {item.pk for item in respuesta.context['vencidos']},
            {vencido.pk},
        )
        self.assertSetEqual(
            {item.pk for item in respuesta.context['proximos_a_vencer']},
            {vence_pronto.pk},
        )


class RevisionCompromisoTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Autoactividad', encargado='Ana Auto', direccion='Calle Auto 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.usuario = User.objects.create_user(
            username='compromisorealizado', email='compromisorealizado@example.org',
            password='Municipal@2026Segura', first_name='Rosa', last_name='Realizado',
        )
        self.usuario.security_profile.correo_verificado = True
        self.usuario.security_profile.delegacion = self.delegacion
        self.usuario.security_profile.save(update_fields=['correo_verificado', 'delegacion'])
        self.funcionario = Funcionario.objects.create(
            nombre='Rosa Realizado', cargo='Funcionario', cuenta=self.usuario, delegacion=self.delegacion,
        )
        self.admin = User.objects.create_superuser(
            username='adminagenda', email='adminagenda@example.org', password='Municipal@2026Segura',
        )
        self.admin.security_profile.correo_verificado = True
        self.admin.security_profile.save(update_fields=['correo_verificado'])
        self.client.force_login(self.admin)

    def test_comentarios_territoriales_y_retiro_del_autor(self):
        rol_local = rol.objects.create(nombre='Rol local para comentarios')
        rol_local.permisos.add(permiso.objects.get_or_create(
            codigo='agenda.view', defaults={'nombre': 'Ver Tubo'},
        )[0])
        UserRole.objects.create(user=self.usuario, rol=rol_local)
        compromiso = Compromiso.objects.create(
            vecino='Vecina de prueba', territorio=self.delegacion,
            descripcion='Consulta vecinal pendiente', responsable=self.admin,
            fecha_compromiso=timezone.localdate() + timedelta(days=5),
        )
        otra = Delegacion.objects.create(nombre='Otro territorio', direccion='Calle Sur 5')
        externo = Compromiso.objects.create(
            vecino='Vecina de prueba', territorio=otra,
            descripcion='Consulta de otra delegación', responsable=self.admin,
            fecha_compromiso=compromiso.fecha_compromiso,
        )
        url = reverse('comentarios_compromiso', args=[compromiso.pk])
        ajeno = compromiso.comentarios.create(autor=self.admin, contenido='Comentario inicial')
        self.client.force_login(self.usuario)
        respuesta = self.client.post(url, {'accion': 'agregar', 'contenido': 'Actualización del vecino'})
        self.assertContains(respuesta, 'Actualización del vecino')
        propio = compromiso.comentarios.get(autor=self.usuario)
        self.assertEqual(self.client.post(url, {'accion': 'eliminar', 'comentario': ajeno.pk}).status_code, 403)
        self.assertEqual(self.client.post(url, {'accion': 'eliminar', 'comentario': propio.pk}).status_code, 200)
        self.assertFalse(compromiso.comentarios.filter(pk=propio.pk).exists())
        self.assertEqual(self.client.get(reverse('comentarios_compromiso', args=[externo.pk])).status_code, 404)

    def _crear_actividad_compromiso(self, compromiso, descripcion):
        return Actividad.objects.create(
            cuenta=self.usuario,
            funcionario=self.funcionario,
            fecha=timezone.localdate(),
            descripcion=descripcion,
            contacto=compromiso.vecino,
            telefono=compromiso.telefono,
            item=None,
            compromiso=compromiso,
            estado=Actividad.ESTADO_CORRECCION,
        )

    def _agregar_evidencia(self, actividad, nombre_archivo):
        return EvidenciaActividad.objects.create(
            actividad=actividad,
            archivo=f'evidencias/actividades/{nombre_archivo}',
            subido_por=self.usuario,
        )

    def test_tarjeta_no_muestra_acceso_sin_actividad_o_sin_evidencias(self):
        compromiso_sin_actividad = Compromiso.objects.create(
            vecino='Vecino sin actividad', telefono='+56912345678', territorio=self.delegacion,
            descripcion='Compromiso sin actividad asociada', responsable=self.usuario,
            fecha_compromiso=timezone.localdate() + timedelta(days=5),
        )
        compromiso_sin_evidencia = Compromiso.objects.create(
            vecino='Vecino sin evidencia', telefono='+56912345678', territorio=self.delegacion,
            descripcion='Compromiso con actividad sin archivo', responsable=self.usuario,
            fecha_compromiso=timezone.localdate() + timedelta(days=5),
        )
        self._crear_actividad_compromiso(compromiso_sin_evidencia, 'Actividad sin evidencia')

        respuesta = self.client.get(reverse('tubo_tablero'), secure=True)

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, compromiso_sin_actividad.vecino)
        self.assertContains(respuesta, compromiso_sin_evidencia.vecino)
        self.assertContains(respuesta, '>0</span>')
        self.assertNotContains(respuesta, 'Ver evidencias ACT-')

    def test_tarjeta_abre_modal_con_evidencias_directas_y_por_actividad(self):
        compromiso = Compromiso.objects.create(
            vecino='Vecino con varias evidencias', telefono='+56912345678', territorio=self.delegacion,
            descripcion='Compromiso con evidencia por actividad', responsable=self.usuario,
            fecha_compromiso=timezone.localdate() + timedelta(days=5),
        )
        actividades = [
            self._crear_actividad_compromiso(compromiso, 'Primera actividad'),
            self._crear_actividad_compromiso(compromiso, 'Segunda actividad'),
        ]
        for actividad in actividades:
            self._agregar_evidencia(actividad, f'evidencia_{actividad.pk}.jpg')
        Evidencia.objects.create(
            titulo='Evidencia directa deprecada', responsable='Rosa Realizado',
            delegacion=self.delegacion, compromiso=compromiso, imagen='legacy/evidencia.jpg',
        )

        respuesta = self.client.get(reverse('tubo_tablero'), secure=True)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, f'data-total-adjuntos="{compromiso.pk}">3</span>')
        self.assertNotContains(respuesta, 'Evidencia directa deprecada')
        modal = reverse('evidencias_compromiso', args=[compromiso.pk])
        self.assertContains(respuesta, f'data-modal-url="{modal}"')
        respuesta = self.client.get(modal, secure=True)
        self.assertContains(respuesta, 'Evidencia directa deprecada')
        for actividad in actividades:
            self.assertContains(respuesta, f'Actividad ACT-{actividad.pk}')
            self.assertContains(respuesta, f'evidencia_{actividad.pk}.jpg')
            detalle = self.client.get(
                reverse('ver_evidencias_actividad', args=[actividad.pk]), secure=True,
            )
            self.assertEqual(detalle.status_code, 200)
            self.assertContains(detalle, f'evidencia_{actividad.pk}.jpg')
        self.assertEqual(respuesta.content.count(b'Actividad ACT-'), 2)

    def _programacion(self, nombre, inicio, fin, activa=True):
        periodo = Periodo.objects.create(nombre=nombre, fecha_inicio=inicio, fecha_fin=fin)
        return ProgramacionPeriodo.objects.create(
            periodo=periodo, instancia=InstanciaProgramacion.objects.create(periodo=periodo, numero=1),
            delegacion=self.delegacion, fecha_inicio=inicio, fecha_fin=fin,
            estado=ProgramacionPeriodo.ESTADO_ACTIVO if activa else ProgramacionPeriodo.ESTADO_PROGRAMADO,
            inicio_real=inicio if activa else None,
        )

    def _compromiso_en_revision(self):
        hoy = timezone.localdate()
        programacion = self._programacion('Período de revisión', hoy, hoy + timedelta(days=10))
        meta = ItemMeta.objects.create(periodo=programacion.periodo, nombre='Informe mensual', meta=5, ponderacion=100)
        item = ItemDesempeno.objects.create(
            funcionario=self.funcionario, programacion=programacion, item_meta=meta, nombre=meta.nombre,
        )
        compromiso = Compromiso.objects.create(
            vecino='Vecino del compromiso', telefono='+56912345678', territorio=self.delegacion,
            descripcion='Reparación de luminaria en plaza', responsable=self.usuario,
            fecha_compromiso=hoy + timedelta(days=5), programacion=programacion,
        )
        return compromiso, item

    def test_conversion_de_revision_por_actividad_preserva_avance_y_decision(self):
        from importlib import import_module
        from types import SimpleNamespace
        from django.apps import apps
        from django.db import connection

        compromiso, item = self._compromiso_en_revision()
        compromiso.revision_por_actividad = True
        compromiso.estado = Compromiso.ESTADO_REALIZADO
        compromiso.save()
        actividad = self._crear_actividad_compromiso(compromiso, f'Compromiso {compromiso.pk}: Gestión')
        Actividad.objects.filter(pk=actividad.pk).update(
            item=item, estado=Actividad.ESTADO_APROBADA, avance_aplicado=True,
            observacion_verificacion='Validación original', verificador=self.usuario,
        )
        ItemDesempeno.objects.filter(pk=item.pk).update(avance=1)
        self._agregar_evidencia(actividad, 'archivo-historico.pdf')
        migracion = import_module('agenda_colectiva.migrations.0021_revision_directa_vigente')
        migracion.convertir_revision_vigente(apps, SimpleNamespace(connection=connection))
        compromiso.refresh_from_db()
        self.assertFalse(compromiso.revision_por_actividad)
        self.assertEqual(compromiso.revision, Compromiso.REVISION_ACEPTADA)
        self.assertEqual(compromiso.comentario_revision, 'Validación original')
        self.assertEqual(compromiso.item, item)
        self.assertEqual(compromiso.actividad_revision_anterior, actividad)
        verificacion = reverse('verificar_compromiso', args=[compromiso.pk])
        respuesta = self.client.post(verificacion, {'estado': Compromiso.REVISION_ACEPTADA},
                                     secure=True, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(respuesta.status_code, 200)
        item.refresh_from_db()
        self.assertEqual(item.avance, 1)

    def test_tablero_oculta_revision_por_actividad_sin_periodo_vigente(self):
        vigente, _ = self._compromiso_en_revision()
        Compromiso.objects.filter(pk=vigente.pk).update(revision_por_actividad=True)
        fuera = Compromiso.objects.create(
            descripcion='Registro anterior que no debe aparecer', territorio=self.delegacion,
            vecino='Vecino anterior', fecha_compromiso=timezone.localdate(), revision_por_actividad=True,
        )
        Compromiso.objects.filter(pk=fuera.pk).update(programacion=None)
        respuesta = self.client.get(reverse('tubo_tablero'), secure=True)
        self.assertContains(respuesta, vigente.descripcion)
        self.assertNotContains(respuesta, fuera.descripcion)

    def test_realizado_exige_item_y_evidencia_y_no_crea_actividad(self):
        compromiso, item = self._compromiso_en_revision()
        cambio = reverse('cambiar_estado', args=[compromiso.pk])
        datos = {'estado': Compromiso.ESTADO_REALIZADO}
        ajax = {'secure': True, 'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        respuesta = self.client.post(cambio, datos, **ajax)
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('ítem vigente', respuesta.json()['error'])
        compromiso.item = item
        compromiso.save()
        respuesta = self.client.post(cambio, datos, **ajax)
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('al menos una evidencia', respuesta.json()['error'])

        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        from evidenciasApp.tests import PNG
        from tempfile import TemporaryDirectory

        evidencias = reverse('evidencias_compromiso', args=[compromiso.pk])
        self.assertNotContains(self.client.get(evidencias, **ajax), 'name="titulo"')
        actividad = self._crear_actividad_compromiso(compromiso, 'Actividad manual')
        with TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            respuesta = self.client.post(evidencias, {
                'imagen': SimpleUploadedFile('foto.png', PNG, content_type='image/png'),
                'titulo': 'Texto manipulado',
            }, **ajax)
            self.assertEqual(respuesta.status_code, 200)
            evidencia = compromiso.evidencias.get()
            self.assertEqual(evidencia.titulo, f'COMP-{compromiso.pk}')
            self.assertContains(self.client.get(evidencias, **ajax), evidencia.imagen_url)

        self.assertEqual(self.client.post(cambio, datos, **ajax).status_code, 200)
        compromiso.refresh_from_db()
        self.assertEqual(compromiso.estado, Compromiso.ESTADO_REALIZADO)
        self.assertEqual(list(compromiso.actividades_app.all()), [actividad])
        bandeja = self.client.get(reverse('dashboard_evidencias'), **ajax)
        self.assertContains(bandeja, f'Compromiso · COMP-{compromiso.pk}')

        verificar = reverse('verificar_compromiso', args=[compromiso.pk])
        correccion = {'estado': Compromiso.REVISION_CORRECCION, 'comentario': 'La fotografía requiere mayor claridad.'}
        self.assertEqual(self.client.post(verificar, correccion, **ajax).status_code, 200)
        compromiso.refresh_from_db()
        self.assertEqual(compromiso.estado, Compromiso.ESTADO_REALIZADO)
        self.assertTrue(compromiso.editable)
        self.assertContains(self.client.get(reverse('tubo_tablero'), **ajax), correccion['comentario'])
        self.assertEqual(self.client.post(reverse('reenviar_compromiso', args=[compromiso.pk]), **ajax).status_code, 302)
        aceptar = {'estado': Compromiso.REVISION_ACEPTADA}
        self.assertEqual(self.client.post(verificar, aceptar, **ajax).status_code, 200)
        self.assertEqual(self.client.post(verificar, aceptar, **ajax).status_code, 200)
        item.refresh_from_db()
        self.funcionario.refresh_from_db()
        self.assertEqual(item.avance, 1)
        self.assertEqual(self.funcionario.avance_actual, 1)
        self.assertEqual(self.client.get(reverse('editar_compromiso', args=[compromiso.pk]), **ajax).status_code, 200)
        rechazar = {'estado': Compromiso.REVISION_RECHAZADA, 'comentario': 'Documento incorrecto para este compromiso.'}
        self.assertEqual(self.client.post(verificar, rechazar, **ajax).status_code, 200)
        self.assertEqual(self.client.post(verificar, rechazar, **ajax).status_code, 200)
        item.refresh_from_db()
        self.assertEqual(item.avance, 0)
        self.assertEqual(self.client.post(evidencias, **ajax).status_code, 403)

    def test_editar_item_de_compromiso_aceptado_revierte_puntaje(self):
        compromiso, item = self._compromiso_en_revision()
        destino = ItemDesempeno.objects.create(
            nombre='Inspecciones realizadas', funcionario=self.funcionario, programacion=compromiso.programacion,
        )
        compromiso.item = item
        compromiso.estado = Compromiso.ESTADO_REALIZADO
        compromiso.revision = Compromiso.REVISION_ACEPTADA
        compromiso.save()
        ItemDesempeno.objects.filter(pk=item.pk).update(avance=1)
        Funcionario.objects.filter(pk=self.funcionario.pk).update(avance_actual=1)
        editar = reverse('editar_compromiso', args=[compromiso.pk])
        datos = {
            'vecino': compromiso.vecino, 'telefono': compromiso.telefono,
            'territorio': self.delegacion.pk, 'responsable': self.usuario.pk,
            'descripcion': compromiso.descripcion, 'fecha_compromiso': compromiso.fecha_compromiso.isoformat(),
            'item': destino.pk,
        }
        ajax = {'secure': True, 'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        formulario = self.client.get(editar, **ajax)
        self.assertContains(formulario, f'value="{compromiso.fecha_compromiso.isoformat()}"')
        respuesta = self.client.post(editar, datos, **ajax)
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.json()['ok'])
        compromiso.refresh_from_db()
        item.refresh_from_db()
        self.funcionario.refresh_from_db()
        self.assertEqual(compromiso.revision, Compromiso.REVISION_PENDIENTE)
        self.assertEqual(compromiso.estado, Compromiso.ESTADO_REALIZADO)
        self.assertEqual(compromiso.item_id, destino.pk)
        self.assertEqual(item.avance, 0)
        self.assertEqual(self.funcionario.avance_actual, 0)

        ProgramacionPeriodo.objects.filter(pk=compromiso.programacion_id).update(
            estado=ProgramacionPeriodo.ESTADO_CERRADO,
        )
        self.assertEqual(self.client.post(editar, datos, **ajax).status_code, 403)

    def test_delegado_solo_gestiona_adjuntos_de_sus_compromisos_y_coordinador_de_otra_delegacion(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings

        propio, _ = self._compromiso_en_revision()
        ajeno = Compromiso.objects.create(
            vecino='Vecina externa', telefono='+56912345678', territorio=self.delegacion,
            descripcion='Compromiso de otra persona', responsable=self.admin,
            fecha_compromiso=propio.fecha_compromiso,
        )
        perfil = rol.objects.create(nombre='Delegado de prueba')
        perfil.permisos.add(*permiso.objects.filter(codigo__in=(
            'agenda.view', 'agenda.manage_delegation',
        )))
        UserRole.objects.create(user=self.usuario, rol=perfil)
        self.client.force_login(self.usuario)

        url_propio = reverse('evidencias_compromiso', args=[propio.pk])
        url_ajeno = reverse('evidencias_compromiso', args=[ajeno.pk])
        tablero = self.client.get(reverse('tubo_tablero'), secure=True)
        self.assertContains(tablero, f'data-modal-url="{url_propio}"', count=1)
        self.assertContains(tablero, f'data-modal-url="{url_ajeno}"', count=1)
        self.assertContains(self.client.get(url_propio, secure=True), 'name="imagen" multiple')
        adjunto = Evidencia.objects.create(titulo='Adjunto ajeno', compromiso=ajeno, subido_por=self.admin,
                                          delegacion=ajeno.territorio, imagen='prueba.pdf')
        lectura = self.client.get(url_ajeno, secure=True)
        self.assertContains(lectura, 'Adjunto ajeno')
        self.assertNotContains(lectura, 'name="imagen"')
        with TemporaryDirectory() as carpeta, override_settings(MEDIA_ROOT=carpeta):
            Path(carpeta, 'prueba.pdf').write_bytes(b'%PDF-1.4')
            descarga = self.client.get(reverse('media', args=['prueba.pdf']), secure=True)
            self.assertEqual(descarga.status_code, 200)
            descarga.close()
            carga = self.client.post(url_propio, {
                'imagen': SimpleUploadedFile('propio.pdf', b'%PDF-1.4'),
            }, secure=True)
            self.assertContains(carga, 'Archivos adjuntados: 1.')
        self.assertEqual(self.client.post(url_ajeno, {'eliminar': adjunto.pk}, secure=True).status_code, 403)

        otra = Delegacion.objects.create(nombre='Otra delegación', direccion='Calle de prueba')
        ajeno.territorio = otra
        ajeno.save()
        self.assertEqual(self.client.get(url_ajeno, secure=True).status_code, 403)
        perfil.permisos.add(*permiso.objects.filter(codigo__in=('agenda.manage_all', 'evidencias.create')))
        tablero = self.client.get(reverse('tubo_tablero'), secure=True)
        self.assertContains(tablero, f'data-modal-url="{url_ajeno}"', count=1)
        modal = self.client.get(url_ajeno, secure=True)
        self.assertContains(modal, 'name="imagen" multiple')
        self.assertContains(modal, 'Enviar evidencia 1 a la papelera')
        archivos = [SimpleUploadedFile(f'prueba-{numero}.pdf', b'%PDF-1.4') for numero in range(11)]
        exceso = self.client.post(url_ajeno, {'imagen': archivos}, secure=True)
        self.assertContains(exceso, 'Selecciona entre uno y diez archivos', status_code=400)
        self.assertEqual(ajeno.evidencias.count(), 1)
        self.assertContains(self.client.post(url_ajeno, {'eliminar': adjunto.pk}, secure=True),
                            'Evidencia enviada a la papelera')

    def test_roles_base_consultan_adjuntos_visibles_y_solo_modifican_los_propios(self):
        from io import StringIO
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from django.core.management import call_command
        from django.test import override_settings

        call_command('crear_roles_base', stdout=StringIO())
        propio, _ = self._compromiso_en_revision()
        ajeno = Compromiso.objects.create(
            vecino='Vecina de prueba', telefono='+56912345678', territorio=self.delegacion,
            descripcion='Compromiso visible de otro responsable', responsable=self.admin,
            fecha_compromiso=propio.fecha_compromiso, programacion=propio.programacion,
            estado=Compromiso.ESTADO_REALIZADO,
        )
        fuera = Delegacion.objects.create(nombre='Territorio excluido', direccion='Calle Norte')
        fuera_de_alcance = Compromiso.objects.create(
            vecino='Vecino de otro territorio', territorio=fuera,
            descripcion='Compromiso asignado fuera del alcance', responsable=self.usuario,
            fecha_compromiso=propio.fecha_compromiso,
        )
        evidencia = Evidencia.objects.create(
            titulo='Documento compartido', imagen='compartido.pdf', compromiso=ajeno,
            delegacion=self.delegacion, subido_por=self.admin,
        )
        Evidencia.objects.create(
            titulo='Documento restringido', imagen='restringido.pdf', compromiso=fuera_de_alcance,
            delegacion=fuera, subido_por=self.admin,
        )
        self.client.force_login(self.usuario)
        modal_propio = reverse('evidencias_compromiso', args=[propio.pk])
        modal_ajeno = reverse('evidencias_compromiso', args=[ajeno.pk])
        modal_fuera = reverse('evidencias_compromiso', args=[fuera_de_alcance.pk])
        opciones = {'secure': True, 'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        with TemporaryDirectory() as carpeta, override_settings(MEDIA_ROOT=carpeta):
            for nombre in ('compartido.pdf', 'restringido.pdf'):
                Path(carpeta, nombre).write_bytes(b'%PDF-1.4')
            for nombre in ('Verificador', 'Funcionario', 'Delegado'):
                with self.subTest(rol=nombre):
                    UserRole.objects.filter(user=self.usuario).delete()
                    UserRole.objects.create(user=self.usuario, rol=rol.objects.get(nombre=nombre))
                    tablero = self.client.get(reverse('tubo_tablero'), secure=True)
                    self.assertContains(tablero, f'data-modal-url="{modal_ajeno}"', count=1)
                    self.assertNotContains(tablero, f'data-modal-url="{modal_fuera}"')
                    self.assertContains(self.client.get(modal_propio, **opciones), 'name="imagen" multiple')
                    consulta = self.client.get(modal_ajeno, **opciones)
                    self.assertContains(consulta, 'Documento compartido')
                    self.assertNotContains(consulta, 'name="imagen"')
                    self.assertNotContains(consulta, 'Enviar evidencia')
                    self.assertEqual(self.client.post(modal_ajeno, {'eliminar': evidencia.pk}, **opciones).status_code, 403)
                    self.assertEqual(self.client.get(modal_fuera, **opciones).status_code, 403)
                    self.assertEqual(self.client.post(modal_fuera, {}, **opciones).status_code, 403)
                    descarga = self.client.get(reverse('media', args=['compartido.pdf']), secure=True)
                    self.assertEqual(descarga.status_code, 200)
                    descarga.close()
                    self.assertEqual(self.client.get(reverse('media', args=['restringido.pdf']), secure=True).status_code, 404)
                    if nombre == 'Verificador':
                        revision = reverse('verificar_compromiso', args=[ajeno.pk])
                        self.assertEqual(self.client.get(revision, **opciones).status_code, 200)

    def test_bandeja_solicita_modal_de_solo_lectura(self):
        compromiso, _ = self._compromiso_en_revision()
        url = reverse('evidencias_compromiso', args=[compromiso.pk]) + '?solo_lectura=1'
        self.assertNotContains(self.client.get(url, secure=True), 'name="imagen"')
        self.assertEqual(self.client.post(url, {}, secure=True).status_code, 403)

    def test_adjunto_se_envia_a_papelera_solo_mientras_es_editable(self):
        compromiso, _ = self._compromiso_en_revision()
        evidencia = Evidencia.objects.create(
            titulo='Evidencia de prueba', responsable='Rosa Realizado',
            delegacion=self.delegacion, compromiso=compromiso, imagen='prueba.jpg',
        )
        url = reverse('evidencias_compromiso', args=[compromiso.pk])
        compromiso.estado = Compromiso.ESTADO_REALIZADO
        compromiso.save()
        self.assertContains(self.client.post(url, {'eliminar': evidencia.pk}, secure=True),
                            'debe conservar al menos una evidencia', status_code=400)
        Evidencia.objects.create(titulo='Respaldo', delegacion=self.delegacion, compromiso=compromiso)
        respuesta = self.client.post(url, {'eliminar': evidencia.pk}, secure=True)
        self.assertContains(respuesta, 'Evidencia enviada a la papelera.')
        self.assertContains(respuesta, 'data-directas="1"')
        self.assertFalse(Evidencia.objects.filter(pk=evidencia.pk).exists())
        self.assertTrue(Evidencia.all_objects.filter(pk=evidencia.pk).exists())
        compromiso.revision = Compromiso.REVISION_ACEPTADA
        compromiso.save()
        self.assertEqual(self.client.post(url, {'eliminar': compromiso.evidencias.get().pk}, secure=True).status_code, 403)

    def test_tanda_guarda_validos_y_mantiene_formulario_abierto(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        from evidenciasApp.tests import PNG
        from tempfile import TemporaryDirectory

        compromiso, _ = self._compromiso_en_revision()
        url = reverse('evidencias_compromiso', args=[compromiso.pk])
        with TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            respuesta = self.client.post(url, {'imagen': [
                SimpleUploadedFile('foto.png', PNG),
                SimpleUploadedFile('informe.pdf', b'%PDF-1.7'),
                SimpleUploadedFile('falso.pdf', b'datos no PDF'),
            ]}, secure=True, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertContains(respuesta, 'Archivos adjuntados: 2', status_code=400)
        self.assertContains(respuesta, 'falso.pdf', status_code=400)
        self.assertContains(respuesta, 'multiple', status_code=400)
        self.assertEqual(compromiso.evidencias.count(), 2)

    def test_traspaso_conserva_finalizados_y_bloquea_aceptacion_sin_item(self):
        from agenda_colectiva.services import trasladar_compromisos
        from django.db import transaction

        compromiso, item = self._compromiso_en_revision()
        anterior = compromiso.programacion
        estados = (Compromiso.REVISION_PENDIENTE, Compromiso.REVISION_ACEPTADA, Compromiso.REVISION_RECHAZADA)
        creados = [Compromiso.objects.create(
            vecino='Vecino del compromiso', telefono='+56912345678', territorio=self.delegacion,
            descripcion='Reparación de luminaria en plaza', responsable=self.usuario,
            fecha_compromiso=compromiso.fecha_compromiso, programacion=anterior, item=item,
            estado=Compromiso.ESTADO_REALIZADO, revision=estado,
        ) for estado in estados]
        hoy = timezone.localdate()
        ProgramacionPeriodo.objects.filter(pk=anterior.pk).update(estado=ProgramacionPeriodo.ESTADO_CERRADO)
        nuevo = self._programacion('Período siguiente', hoy, hoy + timedelta(days=20))
        ItemDesempeno.objects.create(
            nombre=item.nombre, funcionario=self.funcionario, programacion=nuevo, heredado_de=item,
        )
        Evidencia.objects.create(
            titulo=f'COMP-{creados[0].pk}', responsable='Rosa Realizado', delegacion=self.delegacion,
            compromiso=creados[0], imagen='legacy/traspaso.png',
        )
        with transaction.atomic():
            trasladar_compromisos(nuevo, anterior)
        pendiente, aceptado, rechazado = creados
        for row in creados:
            row.refresh_from_db()
        self.assertEqual(aceptado.programacion, anterior)
        self.assertEqual(rechazado.programacion, anterior)
        self.assertEqual(pendiente.programacion, nuevo)
        self.assertIsNone(pendiente.item)
        self.assertTrue(pendiente.requiere_item_traspasado)

        ajax = {'secure': True, 'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        verificar = reverse('verificar_compromiso', args=[pendiente.pk])
        respuesta = self.client.post(verificar, {'estado': Compromiso.REVISION_ACEPTADA}, **ajax)
        self.assertContains(respuesta, 'Asigna un ítem vigente', status_code=400)
        nuevo_item = ItemDesempeno.objects.create(
            nombre='Informe diferente', funcionario=self.funcionario, programacion=nuevo,
        )
        respuesta = self.client.post(reverse('editar_compromiso', args=[pendiente.pk]), {
            'item': nuevo_item.pk, 'descripcion': 'Descripción actualizada',
            'responsable': pendiente.responsable_id, 'territorio': pendiente.territorio_id,
            'vecino': pendiente.vecino, 'telefono': pendiente.telefono,
            'fecha_compromiso': pendiente.fecha_compromiso.isoformat(),
            'version': pendiente.version,
        }, **ajax)
        self.assertEqual(respuesta.status_code, 200)
        pendiente.refresh_from_db()
        self.assertEqual(pendiente.item, nuevo_item)
        self.assertEqual(pendiente.descripcion, 'Descripción actualizada')
        self.assertEqual(self.client.post(verificar, {'estado': Compromiso.REVISION_ACEPTADA}, **ajax).status_code, 200)
        nuevo_item.refresh_from_db()
        self.assertEqual(nuevo_item.avance, 1)

    def test_traspaso_reasigna_item_configurado_para_el_mismo_responsable(self):
        from agenda_colectiva.services import trasladar_compromisos
        from django.db import transaction

        compromiso, item = self._compromiso_en_revision()
        anterior = compromiso.programacion
        compromiso.item = item
        compromiso.save()
        ProgramacionPeriodo.objects.filter(pk=anterior.pk).update(estado=ProgramacionPeriodo.ESTADO_CERRADO)
        hoy = timezone.localdate()
        destino = self._programacion('Período con ítem equivalente', hoy, hoy + timedelta(days=20))
        meta = ItemMeta.objects.create(periodo=destino.periodo, nombre='Informe mensual', meta=5, ponderacion=100)
        equivalente = ItemDesempeno.objects.create(
            nombre='Informe mensual', funcionario=self.funcionario, programacion=destino, item_meta=meta,
        )
        with transaction.atomic():
            trasladar_compromisos(destino, anterior)
            trasladar_compromisos(destino, anterior)

        compromiso.refresh_from_db()
        self.assertEqual(compromiso.programacion, destino)
        self.assertEqual(compromiso.item, equivalente)
        self.assertEqual(compromiso.version, 3)



class CambioEstadoCompromisoTests(TestCase):
    """Cada cambio de estado, incluso un retroceso, queda registrado."""

    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Flujo', encargado='Ana Flujo', direccion='Calle Flujo 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.user = User.objects.create_superuser(
            username='flujoadmin', email='flujo@example.org', password='Municipal@2026Segura',
        )
        self.user.security_profile.correo_verificado = True
        self.user.security_profile.save(update_fields=['correo_verificado'])
        self.client.force_login(self.user)
        self.compromiso = Compromiso.objects.create(
            vecino='Vecino Flujo', telefono='+56912345678', territorio=self.delegacion,
            descripcion='Requerimiento de prueba de flujo de etapas',
            estado=Compromiso.ESTADO_EN_PROCESO,
            fecha_compromiso=timezone.localdate() + timedelta(days=5),
        )

    def test_kanban_carga_arrastre_local_y_selector_con_todos_los_estados(self):
        respuesta = self.client.get(reverse('tubo_tablero'), secure=True)

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'name="vista" value="kanban"')
        self.assertContains(respuesta, 'vendor/sortablejs/Sortable.min.js')
        self.assertContains(respuesta, 'agenda_colectiva/kanban.js')
        self.assertContains(respuesta, 'kanban-drag-handle')
        self.assertContains(respuesta, 'Mover a Ingresado')
        self.assertContains(respuesta, 'Mover a Pendiente')
        self.assertContains(respuesta, 'Mover a Realizado')

    def test_kanban_filtra_por_estado_al_pulsar_columna(self):
        Compromiso.objects.create(
            vecino='Vecino Ingresado', telefono='+56912345678', territorio=self.delegacion,
            descripcion='Otro compromiso de prueba', estado=Compromiso.ESTADO_INGRESADO,
            fecha_compromiso=timezone.localdate() + timedelta(days=6),
        )
        respuesta = self.client.get(
            reverse('tubo_tablero'), {'estado': 'En Proceso'}, secure=True,
        )

        self.assertContains(respuesta, 'Vecino Flujo')
        self.assertNotContains(respuesta, 'Vecino Ingresado')
        self.assertContains(respuesta, 'Ver todos los estados')
        for titulo in ('INGRESADO', 'PENDIENTE', 'EN PROCESO', 'REALIZADO'):
            self.assertContains(respuesta, titulo)

    def test_kanban_permite_filtrar_por_varios_estados_y_alternar_checks(self):
        Compromiso.objects.create(
            vecino='Vecino Pendiente', telefono='+56912345678', territorio=self.delegacion,
            descripcion='Compromiso pendiente de prueba', estado=Compromiso.ESTADO_PENDIENTE,
            fecha_compromiso=timezone.localdate() + timedelta(days=6),
        )
        Compromiso.objects.create(
            vecino='Vecino Ingresado', telefono='+56912345678', territorio=self.delegacion,
            descripcion='Compromiso ingresado de prueba', estado=Compromiso.ESTADO_INGRESADO,
            fecha_compromiso=timezone.localdate() + timedelta(days=7),
        )
        for numero in range(10):
            Compromiso.objects.create(
                vecino=f'Vecino En Proceso {numero}', telefono='+56912345678',
                territorio=self.delegacion, descripcion='Compromiso adicional de prueba',
                estado=Compromiso.ESTADO_EN_PROCESO,
                fecha_compromiso=timezone.localdate() + timedelta(days=8 + numero),
            )

        respuesta = self.client.get(reverse('tubo_tablero'), {
            'estado': [Compromiso.ESTADO_EN_PROCESO, Compromiso.ESTADO_PENDIENTE],
        }, secure=True)

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Vecino Flujo')
        self.assertContains(respuesta, 'Vecino Pendiente')
        self.assertNotContains(respuesta, 'Vecino Ingresado')
        self.assertEqual(respuesta.context['estados_filtro'], [
            Compromiso.ESTADO_PENDIENTE,
            Compromiso.ESTADO_EN_PROCESO,
        ])
        self.assertIn(
            f'estado={Compromiso.ESTADO_EN_PROCESO.replace(" ", "+")}',
            respuesta.context['filtros_estado']['pendiente']['url'],
        )
        self.assertEqual(
            respuesta.context['filtros_estado']['ingresado']['url'],
            f'?estado={Compromiso.ESTADO_PENDIENTE.replace(" ", "+")}'
            f'&estado={Compromiso.ESTADO_EN_PROCESO.replace(" ", "+")}'
            f'&estado={Compromiso.ESTADO_INGRESADO}',
        )
        self.assertContains(
            respuesta,
            'estado=En+Proceso&amp;estado=Pendiente&amp;page_en_proceso=2',
            html=False,
        )

    def test_kanban_al_quitar_el_unico_estado_preserva_busqueda_y_muestra_todos(self):
        respuesta = self.client.get(reverse('tubo_tablero'), {
            'estado': Compromiso.ESTADO_EN_PROCESO,
            'q': 'Vecino',
            'page_pendiente': 2,
        }, secure=True)

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.context['filtros_estado']['en_proceso']['url'],
            '?q=Vecino',
        )
        self.assertEqual(
            respuesta.context['url_todos_estados'],
            '?q=Vecino&vista=kanban',
        )

    def test_calendario_muestra_compromisos_del_mes(self):
        respuesta = self.client.get(reverse('agenda_calendario'), {
            'anio': self.compromiso.fecha_compromiso.year,
            'mes': self.compromiso.fecha_compromiso.month,
        })

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Calendario del Tubo')
        self.assertContains(respuesta, 'Vecino Flujo')

    def test_tarjetas_mantienen_diseno_compacto_en_todos_los_estados(self):
        descripcion = 'Descripción detallada del compromiso. ' * 8
        self.compromiso.descripcion = descripcion
        self.compromiso.save(update_fields=['descripcion'])
        compromisos_adicionales = [
            (Compromiso.ESTADO_INGRESADO, 'Solicitante ingresado'),
            (Compromiso.ESTADO_PENDIENTE, 'Solicitante pendiente'),
            (Compromiso.ESTADO_REALIZADO, 'Solicitante realizado'),
        ]
        for estado, vecino in compromisos_adicionales:
            Compromiso.objects.create(
                vecino=vecino, telefono='+56912345678', territorio=self.delegacion,
                descripcion='Descripción del compromiso adicional', estado=estado,
                fecha_compromiso=timezone.localdate() + timedelta(days=5),
            )

        respuesta = self.client.get(reverse('tubo_tablero'), secure=True)
        contenido = respuesta.content.decode()

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, descripcion[:119] + '…', html=False)
        self.assertContains(respuesta, descripcion)
        for estado, vecino in compromisos_adicionales:
            self.assertContains(respuesta, estado)
            self.assertContains(respuesta, vecino)
        self.assertContains(respuesta, 'Evidencias:')
        self.assertGreaterEqual(contenido.count('Detalles'), 4)

    def test_busqueda_preserva_vista_tabla_y_muestra_columna_de_avances(self):
        CompromisoAvance.objects.create(
            compromiso=self.compromiso,
            estado=self.compromiso.estado,
            observacion='Avance visible en la tabla',
            usuario=self.user,
        )
        respuesta = self.client.get(
            reverse('tubo_tablero'), {'vista': 'tabla', 'q': 'Vecino Flujo'}, secure=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'name="vista" value="tabla"')
        self.assertContains(respuesta, 'Avances')
        self.assertContains(respuesta, 'Historial de avance:')
        self.assertContains(respuesta, 'Avance visible en la tabla')

    def test_edicion_renderiza_mismo_formulario_con_datos_precargados(self):
        fecha_solicitud = timezone.localdate() - timedelta(days=2)
        self.compromiso.fecha_solicitud = fecha_solicitud
        self.compromiso.save(update_fields=['fecha_solicitud'])
        respuesta = self.client.get(
            reverse('editar_compromiso', args=[self.compromiso.pk]), secure=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'data-compromiso-edit-form')
        self.assertContains(respuesta, 'name="vecino_registrado"')
        self.assertContains(respuesta, f'name="fecha_solicitud" value="{fecha_solicitud.isoformat()}"', html=False)
        self.assertContains(respuesta, 'name="version"')
        self.assertContains(respuesta, self.compromiso.descripcion)
        self.assertNotContains(respuesta, 'compromiso-form-grid')
        modal_compartido = respuesta.content.index(b'id="sgrModalForm"')
        self.assertGreater(modal_compartido, respuesta.content.index(b'</footer>'))

    def test_edicion_ajax_devuelve_formulario_compartido_para_modal(self):
        respuesta = self.client.get(
            reverse('editar_compromiso', args=[self.compromiso.pk]),
            secure=True,
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'data-modal-form')
        self.assertContains(respuesta, 'data-compromiso-edit-form')
        self.assertContains(respuesta, 'value="Vecino Flujo"')
        self.assertContains(respuesta, 'name="territorio"')
        self.assertContains(respuesta, 'selected>Delegación Flujo</option>', html=False)
        self.assertContains(respuesta, 'class="compromiso-form-grid"')

    def test_tabla_pagina_resultados_y_conserva_busqueda(self):
        for indice in range(10):
            Compromiso.objects.create(
                vecino=f'Vecino adicional {indice}', telefono='+56912345678', territorio=self.delegacion,
                descripcion='Compromiso adicional para paginación', estado=Compromiso.ESTADO_INGRESADO,
                fecha_compromiso=timezone.localdate() + timedelta(days=5),
            )

        respuesta = self.client.get(
            reverse('tubo_tablero'),
            {'vista': 'tabla', 'q': 'Vecino', 'page': '2', 'per_page': '10'},
            secure=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context['total'], 11)
        self.assertEqual(respuesta.context['page_obj'].number, 2)
        self.assertEqual(len(respuesta.context['compromisos']), 1)
        self.assertContains(respuesta, 'Total de resultados: 11')
        self.assertContains(respuesta, 'name="per_page"')
        self.assertContains(respuesta, 'q=Vecino')

    def test_ajax_desde_tabla_actualiza_solo_fila_y_vacia_observacion(self):
        url = f"{reverse('cambiar_estado', args=[self.compromiso.pk])}?vista=tabla&q=Vecino"
        respuesta = self.client.post(
            url,
            {
                'estado': Compromiso.ESTADO_INGRESADO,
                'observacion': 'Seguimiento corregido',
                'vista': 'tabla',
            },
            secure=True,
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.json()['row_html']
        self.assertIn('Seguimiento corregido', contenido)
        self.assertIn('Historial de avance:', contenido)
        self.assertIn('Mover a...', contenido)
        self.assertNotIn('Mover a Ingresado', contenido)
        self.compromiso.refresh_from_db()
        self.assertEqual(self.compromiso.estado, Compromiso.ESTADO_INGRESADO)
        avance = CompromisoAvance.objects.get(compromiso=self.compromiso)
        self.assertEqual(avance.observacion, 'Seguimiento corregido')

    def test_puede_retroceder_a_etapa_anterior_y_registra_actor(self):
        respuesta = self.client.post(
            reverse('cambiar_estado', args=[self.compromiso.pk]), {'estado': Compromiso.ESTADO_INGRESADO},
            secure=True,
        )
        self.assertEqual(respuesta.status_code, 302)
        self.compromiso.refresh_from_db()
        self.assertEqual(self.compromiso.estado, Compromiso.ESTADO_INGRESADO)
        avance = CompromisoAvance.objects.get(compromiso=self.compromiso)
        self.assertEqual(avance.estado, Compromiso.ESTADO_INGRESADO)
        self.assertEqual(avance.usuario, self.user)

    def test_puede_cambiar_a_otro_estado(self):
        self.compromiso.estado = Compromiso.ESTADO_INGRESADO
        self.compromiso.save(update_fields=['estado'])
        self.client.post(
            reverse('cambiar_estado', args=[self.compromiso.pk]), {'estado': Compromiso.ESTADO_PENDIENTE},
            secure=True,
        )
        self.compromiso.refresh_from_db()
        self.assertEqual(self.compromiso.estado, Compromiso.ESTADO_PENDIENTE)
        self.assertEqual(CompromisoAvance.objects.filter(compromiso=self.compromiso).count(), 1)
        self.assertEqual(self.compromiso.estados_disponibles, [
            Compromiso.ESTADO_INGRESADO, Compromiso.ESTADO_EN_PROCESO, Compromiso.ESTADO_REALIZADO,
        ])

    def test_ajax_cambia_estado_y_retorna_columnas_actualizadas(self):
        respuesta = self.client.post(
            reverse('cambiar_estado', args=[self.compromiso.pk]),
            {'estado': Compromiso.ESTADO_INGRESADO, 'observacion': 'Corrección de seguimiento'},
            secure=True,
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('html', respuesta.json())
        self.assertIn(f'COMP-{self.compromiso.pk}', respuesta.json()['html'])
        avance = CompromisoAvance.objects.get(compromiso=self.compromiso)
        self.assertEqual(avance.observacion, 'Corrección de seguimiento')

    def test_ajax_rechaza_estado_invalido_sin_modificar_compromiso(self):
        respuesta = self.client.post(
            reverse('cambiar_estado', args=[self.compromiso.pk]),
            {'estado': 'Estado inexistente'},
            secure=True,
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(respuesta.json()['error'], 'Estado no válido.')
        self.assertIn('html', respuesta.json())
        self.compromiso.refresh_from_db()
        self.assertEqual(self.compromiso.estado, Compromiso.ESTADO_EN_PROCESO)
        self.assertFalse(CompromisoAvance.objects.filter(compromiso=self.compromiso).exists())

    def test_agenda_muestra_pestanas_de_filtro_y_esqueleto(self):
        respuesta = self.client.get(reverse('tubo_tablero'), secure=True)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'sgr-filter-tabs')
        self.assertContains(respuesta, 'Próximos a vencer')
        self.assertContains(respuesta, 'sgr-skeleton.js')


class InteroperabilidadTuboMovilTests(TestCase):
    def test_realizado_desde_android_aparece_en_bandeja_web_y_admite_reenvio(self):
        hoy = timezone.localdate()
        delegacion = Delegacion.objects.create(nombre='Delegación interoperabilidad')
        usuario = User.objects.create_superuser(username='android-verificador')
        perfil = usuario.security_profile
        perfil.delegacion = delegacion
        perfil.correo_verificado = True
        perfil.save(update_fields=['delegacion', 'correo_verificado'])
        funcionario = Funcionario.objects.create(
            nombre='Persona de prueba', cargo='Funcionario', cuenta=usuario, delegacion=delegacion,
        )
        fin = hoy + timedelta(days=10)
        periodo = Periodo.objects.create(nombre='Medición de prueba', fecha_inicio=hoy, fecha_fin=fin)
        programacion = ProgramacionPeriodo.objects.create(
            periodo=periodo, instancia=InstanciaProgramacion.objects.create(periodo=periodo, numero=1),
            delegacion=delegacion, fecha_inicio=hoy, fecha_fin=fin,
            estado=ProgramacionPeriodo.ESTADO_ACTIVO, inicio_real=hoy,
        )
        meta = ItemMeta.objects.create(periodo=periodo, nombre='Seguimiento', meta=5, ponderacion=100)
        item = ItemDesempeno.objects.create(
            funcionario=funcionario, programacion=programacion, item_meta=meta, nombre=meta.nombre,
        )
        compromiso = Compromiso.objects.create(
            vecino='Vecina de prueba', telefono='912345678', territorio=delegacion,
            descripcion='Seguimiento de interoperabilidad', responsable=usuario,
            fecha_compromiso=hoy + timedelta(days=5),
        )
        self.client.force_login(usuario)
        url = reverse('api_tubo_mover', args=[compromiso.pk])
        datos = {'version': compromiso.version, 'estado': Compromiso.ESTADO_REALIZADO}
        respuesta = self.client.post(url, datos, content_type='application/json')
        self.assertEqual(respuesta.status_code, 409)
        self.assertEqual(respuesta.json()['error'], 'item_required')
        compromiso.refresh_from_db()
        self.assertEqual(compromiso.estado, Compromiso.ESTADO_INGRESADO)

        compromiso.item = item
        compromiso.save()
        datos['version'] = compromiso.version
        respuesta = self.client.post(url, datos, content_type='application/json')
        self.assertEqual(respuesta.status_code, 409)
        self.assertEqual(respuesta.json()['error'], 'evidence_required')

        Evidencia.objects.create(
            titulo=f'COMP-{compromiso.pk}', responsable='Persona de prueba',
            compromiso=compromiso, delegacion=delegacion, imagen='prueba.png',
        )
        respuesta = self.client.post(url, datos, content_type='application/json')
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.assertEqual(respuesta.json()['compromiso']['revision'], Compromiso.REVISION_PENDIENTE)
        bandeja = self.client.get(reverse('dashboard_evidencias'))
        pendientes = next(g for g in bandeja.context['grupos_compromisos'] if g['clave'] == 'pendientes')
        self.assertIn(compromiso, pendientes['pagina'].object_list)

        revision = self.client.post(reverse('verificar_compromiso', args=[compromiso.pk]), {
            'estado': Compromiso.REVISION_CORRECCION,
            'comentario': 'Se solicita una fotografía más clara.',
        })
        self.assertEqual(revision.status_code, 302)
        compromiso.refresh_from_db()
        self.assertEqual(compromiso.revision, Compromiso.REVISION_CORRECCION)
        respuesta = self.client.post(reverse('api_tubo_reenviar', args=[compromiso.pk]), {
            'version': compromiso.version,
        }, content_type='application/json')
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        registro = respuesta.json()['compromiso']
        self.assertEqual(registro['estado'], Compromiso.ESTADO_REALIZADO)
        self.assertEqual(registro['revision'], Compromiso.REVISION_PENDIENTE)
