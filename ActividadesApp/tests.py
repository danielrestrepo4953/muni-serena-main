from tempfile import TemporaryDirectory
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from configurarMetasApp.models import ItemMeta, Periodo
from ficha_desempeno.models import Funcionario, ItemDesempeno
from gestion_institucional.models import Delegacion
from gestorPeriodosApp.models import InstanciaProgramacion, ProgramacionPeriodo
from gestorPeriodosApp.services import iniciar_programacion
from rolCRUDApp.models import UserRole, permiso, rol
from vecinosApp.models import Vecino

from .models import (
    Actividad,
    EvidenciaActividad,
    VerificacionActividad,
    actividad_en_periodo_cerrado,
    periodo_de_actividad,
    programacion_de_actividad,
)


User = get_user_model()

PNG = (
    b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
    b'\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01'
    b'\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82'
)


class ActividadesAppTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Actividades Test', encargado='Encargado',
            direccion='Calle 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.owner = User.objects.create_user(
            username='owneract', email='owneract@example.org', password='Municipal@2026Segura',
        )
        self.owner.security_profile.correo_verificado = True
        self.owner.security_profile.delegacion = self.delegacion
        self.owner.security_profile.save()

        self.editor_role = rol.objects.create(
            nombre='Editor actividades test',
            descripcion='Edita actividades',
        )
        self.editor_role.permisos.add(*permiso.objects.filter(
            codigo__in=['actividades.view', 'actividades.edit', 'delegaciones.view'],
        ))
        UserRole.objects.create(user=self.owner, rol=self.editor_role)

        self.verificador = User.objects.create_user(
            username='verificact', email='verificact@example.org', password='Municipal@2026Segura',
        )
        self.verificador.security_profile.correo_verificado = True
        self.verificador.security_profile.delegacion = self.delegacion
        self.verificador.security_profile.save()

        role = rol.objects.create(
            nombre='Verificador actividades test',
            descripcion='Verifica actividades',
            valida_evidencias=True,
        )
        role.permisos.add(*permiso.objects.filter(codigo__in=[
            'actividades.view', 'evidencias.view',
        ]))
        UserRole.objects.create(user=self.verificador, rol=role)

        hoy = timezone.localdate()
        self.periodo = Periodo.objects.create(
            nombre='Período actividades test',
            fecha_inicio=hoy - timedelta(days=10),
            fecha_fin=hoy + timedelta(days=10),
        )
        self.item_meta = ItemMeta.objects.create(
            periodo=self.periodo, nombre='Ítem meta test', meta=10, ponderacion=100,
        )
        self.funcionario = Funcionario.objects.create(
            nombre='Funcionario Test', cargo='Funcionario',
            cuenta=self.owner, delegacion=self.delegacion,
        )
        self.item = ItemDesempeno.objects.create(
            funcionario=self.funcionario, item_meta=self.item_meta,
            nombre='Ítem desempeño test', meta=10, avance=0, ponderador=100,
        )
        self.actividad = Actividad.objects.create(
            cuenta=self.owner, funcionario=self.funcionario,
            fecha=hoy, descripcion='Actividad de prueba con veinte letras',
            contacto='Vecino Test', telefono='912345678',
            item=self.item, cantidad=3,
        )

    def test_opciones_del_formulario_buscan_vecinos_items_y_compromisos(self):
        from agenda_colectiva.models import Compromiso

        self.client.force_login(self.owner)
        vecino = Vecino.objects.create(
            nombre='Vecina Ejemplo', rut='12345678-5', telefono='912345678',
            direccion='Calle Uno', territorio=self.delegacion,
        )
        compromiso = Compromiso.objects.create(
            vecino='Vecina Ejemplo', responsable=self.owner, territorio=self.delegacion,
            fecha_compromiso=timezone.localdate(),
        )
        url = reverse('opciones_actividad')
        parametros = {'delegacion': self.delegacion.pk, 'funcionario': self.funcionario.pk}
        for consulta in ('Vecina', '12345678'):
            resultado = self.client.get(url, {**parametros, 'q': consulta})
            self.assertEqual(resultado.status_code, 200)
            self.assertEqual([v['value'] for v in resultado.json()['vecinos']], [vecino.pk])
        resultado = self.client.get(url, parametros)
        self.assertEqual(resultado.status_code, 200)
        self.assertIn(self.item.pk, [item['id'] for item in resultado.json()['items']])
        self.assertIn(compromiso.pk, [c['id'] for c in resultado.json()['compromisos']])

    def test_alta_global_preserva_autor_contacto_y_delegacion_destino(self):
        from .forms import ActividadForm
        from vecinosApp.models import Vecino

        admin = User.objects.create_superuser('actividades-global', 'actividades-global@example.org')
        territorio = Delegacion.objects.create(nombre='Destino actividades', direccion='Calle del destino')
        cuenta = User.objects.create_user('funcionario-destino')
        funcionario = Funcionario.objects.create(nombre='Funcionario Destino', cuenta=cuenta, delegacion=territorio)
        vecino = Vecino.objects.create(
            nombre='Vecina Destino', rut='11.111.111-1', telefono='+56912345678',
            direccion='Calle Destino', territorio=territorio, estado=True,
        )
        datos = {'delegacion': territorio.pk, 'funcionario': funcionario.pk, 'vecino': vecino.pk,
                 'fecha': timezone.localdate(), 'descripcion': 'Visita domiciliaria para orientar a la vecina',
                 'contacto': 'Nombre Falsificado', 'telefono': '0000'}
        form = ActividadForm(datos, user=admin, actor=admin)
        self.assertTrue(form.is_valid(), form.errors)
        actividad = form.save()
        self.assertEqual(actividad.delegacion, territorio)
        self.assertEqual(actividad.vecino, vecino)
        self.assertEqual(actividad.registrado_por, admin)
        self.assertEqual(actividad.cuenta, cuenta)
        self.assertEqual((actividad.contacto, actividad.telefono), (vecino.nombre, vecino.telefono))
        self.assertIsNone(actividad.item_id)
        local = ActividadForm(datos, user=self.owner, actor=self.owner)
        self.assertFalse(local.is_valid())
        self.assertIn('vecino', local.errors)

    def _verificar(self, estado):
        return self.client.post(
            reverse('actividades_app_verificar', args=[self.actividad.pk]),
            {'estado': estado, 'observacion': 'Revisión de prueba'},
        )

    def test_cierra_actividad_sin_aplicar_avance(self):
        self.client.force_login(self.owner)
        avance_antes = self.item.avance

        respuesta = self.client.post(
            reverse('actividades_app_cerrar', args=[self.actividad.pk]),
            {'observacion': 'Cerrada desde la agenda colectiva'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.json()['ok'])
        self.actividad.refresh_from_db()
        self.assertEqual(self.actividad.estado, Actividad.ESTADO_CERRADA)
        self.item.refresh_from_db()
        self.assertEqual(self.item.avance, avance_antes)
        self.assertTrue(VerificacionActividad.objects.filter(
            actividad=self.actividad, estado=Actividad.ESTADO_CERRADA,
        ).exists())

    def test_listado_muestra_rut_del_vecino_registrado(self):
        self.client.force_login(self.owner)
        Vecino.objects.create(
            nombre='Vecino Test', rut='12.345.678-5', direccion='Calle 1',
            telefono='912345678', territorio=self.delegacion,
        )

        respuesta = self.client.get(reverse('actividades_app_lista'))

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'RUT: 12.345.678-5')

    def test_crear_desde_compromiso_vuelve_al_compromiso(self):
        from agenda_colectiva.models import Compromiso

        self.client.force_login(self.owner)
        self.editor_role.permisos.add(
            *permiso.objects.filter(codigo='actividades.create'),
        )
        compromiso = Compromiso.objects.create(
            vecino='Vecino Retorno', telefono='+56911112222', territorio=self.delegacion,
            descripcion='Compromiso para volver después de crear la actividad',
            responsable=self.owner, fecha_compromiso=timezone.localdate() + timedelta(days=3),
        )

        respuesta = self.client.post(reverse('actividades_app_crear'), {
            'fecha': timezone.localdate().isoformat(),
            'descripcion': 'Actividad creada desde el compromiso con retorno',
            'compromiso': compromiso.pk,
        })

        self.assertEqual(respuesta.status_code, 302)
        self.assertIn(f'compromiso={compromiso.pk}', respuesta['Location'])
        self.assertTrue(Actividad.objects.filter(compromiso=compromiso).exists())

    def _agregar_evidencia(self):
        EvidenciaActividad.objects.create(
            actividad=self.actividad,
            archivo=f'actividades/test-{self.actividad.pk}.png',
            subido_por=self.owner,
        )

    def test_edicion_modal_agrega_multiples_evidencias(self):
        self.client.force_login(self.owner)
        vecino = Vecino.objects.create(
            nombre='Vecino Actividades',
            rut='11111111-1',
            direccion='Calle 2',
            telefono='912345678',
            territorio=self.delegacion,
        )
        url = reverse('actividades_app_editar', args=[self.actividad.pk])
        respuesta = self.client.get(url, HTTP_X_REQUESTED_WITH='XMLHttpRequest')

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'name="evidencias"')
        self.assertContains(respuesta, 'multiple')
        self.assertContains(respuesta, 'enctype="multipart/form-data"')

        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            EvidenciaActividad.objects.create(
                actividad=self.actividad,
                archivo=SimpleUploadedFile('evidencia-anterior.png', b'anterior', content_type='image/png'),
                subido_por=self.owner,
            )
            respuesta = self.client.post(url, {
                'fecha': timezone.localdate().isoformat(),
                'descripcion': 'Actividad editada con dos archivos de evidencia',
                'contacto': vecino.nombre,
                'telefono': vecino.telefono,
                'vecino': str(vecino.pk),
                'item': str(self.item.pk),
                'compromiso': '',
                'evidencias': [
                    SimpleUploadedFile('foto-uno.png', PNG, content_type='image/png'),
                    SimpleUploadedFile('foto-dos.png', PNG, content_type='image/png'),
                ],
            }, HTTP_X_REQUESTED_WITH='XMLHttpRequest')

            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(self.actividad.evidencias.count(), 3)

    def test_solo_aprobada_aplica_avance_una_vez(self):
        self.client.force_login(self.verificador)
        self._agregar_evidencia()
        self._verificar('Aprobada')
        self.actividad.refresh_from_db()
        self.item.refresh_from_db()
        self.funcionario.refresh_from_db()
        self.assertEqual(self.actividad.estado, Actividad.ESTADO_APROBADA)
        self.assertTrue(self.actividad.avance_aplicado)
        self.assertEqual(self.item.avance, 3)
        self.assertEqual(self.funcionario.avance_actual, 3)

        self._verificar('Aprobada')
        self.item.refresh_from_db()
        self.funcionario.refresh_from_db()
        self.assertEqual(self.item.avance, 3)
        self.assertEqual(self.funcionario.avance_actual, 3)

    def test_rechazo_revierte_avance(self):
        self.client.force_login(self.verificador)
        self._agregar_evidencia()
        self._verificar('Aprobada')
        self._verificar('Rechazada')
        self.actividad.refresh_from_db()
        self.item.refresh_from_db()
        self.funcionario.refresh_from_db()
        self.assertEqual(self.actividad.estado, Actividad.ESTADO_RECHAZADA)
        self.assertFalse(self.actividad.avance_aplicado)
        self.assertEqual(self.item.avance, 0)
        self.assertEqual(self.funcionario.avance_actual, 0)

    def test_no_permite_cambiar_estado_de_actividad_en_periodo_cerrado(self):
        hoy = timezone.localdate()
        inicio = hoy - timedelta(days=10)
        self.periodo.delegaciones.add(self.delegacion)
        instancia = InstanciaProgramacion.objects.create(periodo=self.periodo, numero=1)
        programacion = ProgramacionPeriodo.objects.create(
            periodo=self.periodo,
            instancia=instancia,
            delegacion=self.delegacion,
            fecha_inicio=inicio,
            fecha_fin=hoy,
            estado=ProgramacionPeriodo.ESTADO_CERRADO,
            inicio_real=inicio,
            cierre_real=hoy,
        )
        self.item.programacion = programacion
        self.item.save(update_fields=['programacion'])
        self.client.force_login(self.verificador)

        respuesta = self._verificar(Actividad.ESTADO_APROBADA)

        self.actividad.refresh_from_db()
        self.item.refresh_from_db()
        self.funcionario.refresh_from_db()
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(self.actividad.estado, Actividad.ESTADO_PENDIENTE)
        self.assertFalse(self.actividad.avance_aplicado)
        self.assertEqual(self.item.avance, 0)
        self.assertEqual(self.funcionario.avance_actual, 0)
        self.assertFalse(VerificacionActividad.objects.filter(actividad=self.actividad).exists())
        tablero = self.client.get(reverse('dashboard_evidencias'))
        self.assertEqual(tablero.status_code, 200)
        self.assertContains(tablero, 'Período cerrado; actividad congelada.')
        self.assertNotContains(
            tablero,
            reverse('actividades_app_verificar', args=[self.actividad.pk]),
        )

    def test_bloquea_verificacion_si_el_item_pertenece_a_programacion_cerrada(self):
        hoy = timezone.localdate()
        self.periodo.delegaciones.add(self.delegacion)
        instancia_cerrada = InstanciaProgramacion.objects.create(periodo=self.periodo, numero=1)
        programacion_cerrada = ProgramacionPeriodo.objects.create(
            periodo=self.periodo,
            instancia=instancia_cerrada,
            delegacion=self.delegacion,
            fecha_inicio=hoy - timedelta(days=10),
            fecha_fin=hoy,
            estado=ProgramacionPeriodo.ESTADO_CERRADO,
            inicio_real=hoy - timedelta(days=10),
            cierre_real=hoy,
        )
        periodo_actual = Periodo.objects.create(
            nombre='Período actual actividades test',
            fecha_inicio=hoy,
            fecha_fin=hoy + timedelta(days=10),
        )
        periodo_actual.delegaciones.add(self.delegacion)
        instancia_actual = InstanciaProgramacion.objects.create(periodo=periodo_actual, numero=1)
        ProgramacionPeriodo.objects.create(
            periodo=periodo_actual,
            instancia=instancia_actual,
            delegacion=self.delegacion,
            fecha_inicio=hoy,
            fecha_fin=hoy + timedelta(days=10),
            estado=ProgramacionPeriodo.ESTADO_ACTIVO,
            inicio_real=hoy,
        )
        self.item.programacion = programacion_cerrada
        self.item.save(update_fields=['programacion'])
        self.client.force_login(self.verificador)

        respuesta = self.client.post(
            reverse('actividades_app_verificar', args=[self.actividad.pk]),
            {'estado': Actividad.ESTADO_RECHAZADA, 'observacion': 'Revisión de prueba'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        self.actividad.refresh_from_db()
        self.assertEqual(respuesta.status_code, 400)
        self.assertContains(respuesta, 'data-modal-form', status_code=400)
        self.assertContains(
            respuesta,
            'La actividad pertenece a un período cerrado y no es posible cambiar su estado.',
            status_code=400,
        )
        self.assertNotIn('<html', respuesta.content.decode())
        self.assertEqual(self.actividad.estado, Actividad.ESTADO_PENDIENTE)
        self.assertFalse(VerificacionActividad.objects.filter(actividad=self.actividad).exists())

    def test_coordinador_aprueba_actividad_cerrada_sin_sumar_avance(self):
        hoy = timezone.localdate()
        self.periodo.delegaciones.add(self.delegacion)
        instancia = InstanciaProgramacion.objects.create(periodo=self.periodo, numero=1)
        programacion = ProgramacionPeriodo.objects.create(
            periodo=self.periodo,
            instancia=instancia,
            delegacion=self.delegacion,
            fecha_inicio=hoy - timedelta(days=10),
            fecha_fin=hoy,
            estado=ProgramacionPeriodo.ESTADO_CERRADO,
            inicio_real=hoy - timedelta(days=10),
            cierre_real=hoy,
        )
        self.item.programacion = programacion
        self.item.save(update_fields=['programacion'])
        self._agregar_evidencia()

        coordinador = User.objects.create_user(
            username='coordinadoract', email='coordinadoract@example.org',
            password='Municipal@2026Segura',
        )
        coordinador.security_profile.correo_verificado = True
        coordinador.security_profile.delegacion = self.delegacion
        coordinador.security_profile.save()
        rol_coordinador = rol.objects.create(
            nombre='Coordinador actividades test',
            descripcion='Puede verificar períodos cerrados',
            valida_evidencias=True,
        )
        rol_coordinador.permisos.add(*permiso.objects.filter(codigo__in=[
            'actividades.view', 'actividades.verify_closed_period', 'evidencias.view',
        ]))
        UserRole.objects.create(user=coordinador, rol=rol_coordinador)
        self.client.force_login(coordinador)

        respuesta = self._verificar(Actividad.ESTADO_APROBADA)

        self.actividad.refresh_from_db()
        self.item.refresh_from_db()
        self.funcionario.refresh_from_db()
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(self.actividad.estado, Actividad.ESTADO_APROBADA)
        self.assertFalse(self.actividad.avance_aplicado)
        self.assertEqual(self.item.avance, 0)
        self.assertEqual(self.funcionario.avance_actual, 0)
        tablero = self.client.get(reverse('dashboard_evidencias'))
        self.assertContains(tablero, 'Período actividades test')
        self.assertContains(
            tablero,
            reverse('actividades_app_verificar', args=[self.actividad.pk]),
        )

    def test_coordinador_rechaza_actividad_cerrada_sin_restar_avance(self):
        hoy = timezone.localdate()
        self.periodo.delegaciones.add(self.delegacion)
        instancia = InstanciaProgramacion.objects.create(periodo=self.periodo, numero=1)
        programacion = ProgramacionPeriodo.objects.create(
            periodo=self.periodo,
            instancia=instancia,
            delegacion=self.delegacion,
            fecha_inicio=hoy - timedelta(days=10),
            fecha_fin=hoy,
            estado=ProgramacionPeriodo.ESTADO_CERRADO,
            inicio_real=hoy - timedelta(days=10),
            cierre_real=hoy,
        )
        self.item.programacion = programacion
        self.item.avance = self.actividad.cantidad
        self.item.save(update_fields=['programacion', 'avance'])
        self.funcionario.avance_actual = self.actividad.cantidad
        self.funcionario.save(update_fields=['avance_actual'])
        self.actividad.estado = Actividad.ESTADO_APROBADA
        self.actividad.avance_aplicado = True
        self.actividad.save(update_fields=['estado', 'avance_aplicado'])

        coordinador = User.objects.create_user(
            username='coordinadorrechaza', email='coordinadorrechaza@example.org',
            password='Municipal@2026Segura',
        )
        coordinador.security_profile.correo_verificado = True
        coordinador.security_profile.delegacion = self.delegacion
        coordinador.security_profile.save()
        rol_coordinador = rol.objects.create(
            nombre='Coordinador rechazo actividades test',
            descripcion='Puede verificar períodos cerrados',
            valida_evidencias=True,
        )
        rol_coordinador.permisos.add(*permiso.objects.filter(codigo__in=[
            'actividades.view', 'actividades.verify_closed_period',
        ]))
        UserRole.objects.create(user=coordinador, rol=rol_coordinador)
        self.client.force_login(coordinador)

        respuesta = self._verificar(Actividad.ESTADO_RECHAZADA)

        self.actividad.refresh_from_db()
        self.item.refresh_from_db()
        self.funcionario.refresh_from_db()
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(self.actividad.estado, Actividad.ESTADO_RECHAZADA)
        self.assertTrue(self.actividad.avance_aplicado)
        self.assertEqual(self.item.avance, self.actividad.cantidad)
        self.assertEqual(self.funcionario.avance_actual, self.actividad.cantidad)

    def test_funcionario_solo_ve_actividades_del_periodo_actual(self):
        funcionario_user = User.objects.create_user(
            username='funcionarioperiodo', email='funcionarioperiodo@example.org',
            password='Municipal@2026Segura',
        )
        funcionario_user.security_profile.correo_verificado = True
        funcionario_user.security_profile.delegacion = self.delegacion
        funcionario_user.security_profile.save()
        rol_funcionario = rol.objects.create(
            nombre='Funcionario lista actividades test',
            descripcion='Ve su registro de actividades',
        )
        rol_funcionario.permisos.add(*permiso.objects.filter(codigo__in=[
            'actividades.view', 'evidencias.view',
        ]))
        UserRole.objects.create(user=funcionario_user, rol=rol_funcionario)
        funcionario = Funcionario.objects.create(
            nombre='Funcionario período test',
            cargo='Funcionario',
            cuenta=funcionario_user,
            delegacion=self.delegacion,
        )
        item_actual = ItemDesempeno.objects.create(
            funcionario=funcionario,
            item_meta=self.item_meta,
            nombre=self.item_meta.nombre,
            meta=self.item_meta.meta,
            ponderador=self.item_meta.ponderacion,
        )
        periodo_anterior = Periodo.objects.create(
            nombre='Período anterior actividades test',
            fecha_inicio=timezone.localdate() - timedelta(days=30),
            fecha_fin=timezone.localdate() - timedelta(days=20),
            estado=Periodo.ESTADO_CERRADO,
        )
        item_meta_anterior = ItemMeta.objects.create(
            periodo=periodo_anterior,
            nombre='Ítem período anterior',
            meta=10,
            ponderacion=100,
        )
        item_anterior = ItemDesempeno.objects.create(
            funcionario=funcionario,
            item_meta=item_meta_anterior,
            nombre=item_meta_anterior.nombre,
            meta=item_meta_anterior.meta,
            ponderador=item_meta_anterior.ponderacion,
        )
        actividad_actual = Actividad.objects.create(
            cuenta=funcionario_user,
            funcionario=funcionario,
            fecha=timezone.localdate(),
            descripcion='Actividad vigente para el funcionario',
            contacto='Vecino actual',
            telefono='912345678',
            item=item_actual,
        )
        actividad_anterior = Actividad.objects.create(
            cuenta=funcionario_user,
            funcionario=funcionario,
            fecha=periodo_anterior.fecha_inicio,
            descripcion='Actividad antigua para el funcionario',
            contacto='Vecino anterior',
            telefono='912345678',
            item=item_anterior,
        )
        self.client.force_login(funcionario_user)

        respuesta = self.client.get(
            reverse('actividades_app_lista'),
            {'periodo': periodo_anterior.pk},
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, f'ACT-{actividad_actual.pk}')
        self.assertNotContains(respuesta, f'ACT-{actividad_anterior.pk}')
        self.assertNotContains(respuesta, f'ACT-{self.actividad.pk}')
        self.assertNotContains(respuesta, 'Todos los períodos')

        tablero = self.client.get(reverse('dashboard_evidencias'))
        self.assertContains(tablero, f'ACT-{actividad_actual.pk}')
        self.assertNotContains(tablero, f'ACT-{actividad_anterior.pk}')
        self.assertNotContains(tablero, f'ACT-{self.actividad.pk}')
        detalle_anterior = self.client.get(reverse(
            'ver_evidencias_actividad',
            args=[actividad_anterior.pk],
        ))
        self.assertEqual(detalle_anterior.status_code, 404)

        self.client.force_login(self.owner)
        historial = self.client.get(reverse('actividades_app_lista'))
        self.assertContains(historial, f'ACT-{actividad_actual.pk}')
        self.assertContains(historial, f'ACT-{actividad_anterior.pk}')

    def test_iniciar_periodo_traslada_actividades_no_finalizadas_al_item_nuevo(self):
        hoy = timezone.localdate()
        self.periodo.delegaciones.add(self.delegacion)
        meta_anterior = self.item_meta
        meta_anterior.nombre = 'Ítem heredable de actividades'
        meta_anterior.save(update_fields=['nombre'])
        meta_anterior.roles.add(self.editor_role)
        self.item.nombre = meta_anterior.nombre
        instancia_anterior = InstanciaProgramacion.objects.create(periodo=self.periodo, numero=1)
        programacion_anterior = ProgramacionPeriodo.objects.create(
            periodo=self.periodo,
            instancia=instancia_anterior,
            delegacion=self.delegacion,
            fecha_inicio=hoy - timedelta(days=10),
            fecha_fin=hoy - timedelta(days=1),
            estado=ProgramacionPeriodo.ESTADO_ACTIVO,
            inicio_real=hoy - timedelta(days=10),
        )
        self.item.programacion = programacion_anterior
        self.item.save(update_fields=['programacion', 'nombre'])
        periodo_nuevo = Periodo.objects.create(
            nombre='Período nuevo actividades test',
            fecha_inicio=hoy,
            fecha_fin=hoy + timedelta(days=10),
        )
        periodo_nuevo.delegaciones.add(self.delegacion)
        meta_nueva = ItemMeta.objects.create(
            periodo=periodo_nuevo,
            nombre=meta_anterior.nombre,
            meta=20,
            ponderacion=100,
        )
        meta_nueva.roles.add(self.editor_role)
        instancia_nueva = InstanciaProgramacion.objects.create(periodo=periodo_nuevo, numero=1)
        programacion_nueva = ProgramacionPeriodo.objects.create(
            periodo=periodo_nuevo,
            instancia=instancia_nueva,
            delegacion=self.delegacion,
            fecha_inicio=hoy,
            fecha_fin=hoy + timedelta(days=10),
        )
        correccion = Actividad.objects.create(
            cuenta=self.owner,
            funcionario=self.funcionario,
            fecha=hoy - timedelta(days=1),
            descripcion='Actividad con corrección solicitada en período cerrado',
            contacto='Vecino corrección',
            telefono='912345678',
            item=self.item,
            estado=Actividad.ESTADO_CORRECCION,
        )
        aprobada = Actividad.objects.create(
            cuenta=self.owner,
            funcionario=self.funcionario,
            fecha=hoy - timedelta(days=1),
            descripcion='Actividad aprobada del período cerrado',
            contacto='Vecino aprobada',
            telefono='912345678',
            item=self.item,
            estado=Actividad.ESTADO_APROBADA,
        )
        rechazada = Actividad.objects.create(
            cuenta=self.owner,
            funcionario=self.funcionario,
            fecha=hoy - timedelta(days=1),
            descripcion='Actividad rechazada del período cerrado',
            contacto='Vecino rechazada',
            telefono='912345678',
            item=self.item,
            estado=Actividad.ESTADO_RECHAZADA,
        )

        self.assertEqual(iniciar_programacion(programacion_nueva, fecha=hoy), 1)

        item_nuevo = ItemDesempeno.objects.get(programacion=programacion_nueva)
        self.actividad.refresh_from_db()
        correccion.refresh_from_db()
        aprobada.refresh_from_db()
        rechazada.refresh_from_db()
        self.assertEqual(self.actividad.item_id, item_nuevo.pk)
        self.assertEqual(correccion.item_id, item_nuevo.pk)
        self.assertEqual(aprobada.item_id, self.item.pk)
        self.assertEqual(rechazada.item_id, self.item.pk)
        self.assertEqual(periodo_de_actividad(self.actividad).pk, periodo_nuevo.pk)
        self.assertEqual(programacion_de_actividad(self.actividad).pk, programacion_nueva.pk)
        self.assertFalse(actividad_en_periodo_cerrado(self.actividad))

        self._agregar_evidencia()
        self.client.force_login(self.verificador)
        self._verificar(Actividad.ESTADO_APROBADA)
        self._verificar(Actividad.ESTADO_APROBADA)
        item_nuevo.refresh_from_db()
        self.funcionario.refresh_from_db()
        self.actividad.refresh_from_db()
        self.assertTrue(self.actividad.avance_aplicado)
        self.assertEqual(item_nuevo.avance, self.actividad.cantidad)
        self.assertEqual(self.funcionario.avance_actual, self.actividad.cantidad)
