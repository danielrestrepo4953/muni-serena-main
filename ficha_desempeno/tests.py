from io import StringIO
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from configurarMetasApp.models import Periodo
from gestorPeriodosApp.models import InstanciaProgramacion, ProgramacionPeriodo
from gestion_institucional.models import Delegacion
from rolCRUDApp.models import UserRole, permiso, rol
from .forms import ReconocimientoForm
from .models import (
    AjusteDesempenoSnapshot,
    CompromisoDesempenoSnapshot,
    EvidenciaDesempenoSnapshot,
    Funcionario,
    ItemDesempeno,
    ItemDesempenoSnapshot,
    Reconocimiento,
    RendimientoPeriodoSnapshot,
)

User = get_user_model()


class ReconocimientosDelegacionTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación reconocimientos', encargado='Ana Reconocimientos',
            direccion='Calle Reconocimientos 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.admin = User.objects.create_superuser(
            username='adminreconocimientos', email='adminreconocimientos@example.org',
            password='Municipal@2026Segura',
        )
        self.admin.security_profile.correo_verificado = True
        self.admin.security_profile.save(update_fields=['correo_verificado'])
        self.funcionario_user = User.objects.create_user(
            username='funcionarioreconocimientos', email='funcionarioreconocimientos@example.org',
            password='Municipal@2026Segura',
        )
        self.funcionario_user.security_profile.delegacion = self.delegacion
        self.funcionario_user.security_profile.save(update_fields=['delegacion'])
        self.funcionario = Funcionario.objects.create(
            nombre='Funcionario Reconocimientos', cargo='Funcionario',
            cuenta=self.funcionario_user, delegacion=self.delegacion,
        )
        self.periodo = Periodo.objects.create(
            nombre='Período reconocimientos',
            fecha_inicio=timezone.localdate() - timedelta(days=2),
            fecha_fin=timezone.localdate() + timedelta(days=10),
        )
        self.periodo.delegaciones.add(self.delegacion)
        self.client.force_login(self.admin)

    def _crear_delegado(self):
        delegado = User.objects.create_user(
            username='delegadoreconocimientos', email='delegadoreconocimientos@example.org',
            password='Municipal@2026Segura',
        )
        delegado.security_profile.correo_verificado = True
        delegado.security_profile.delegacion = self.delegacion
        delegado.security_profile.save(update_fields=['correo_verificado', 'delegacion'])
        rol_delegado = rol.objects.create(nombre='Delegado ajustes test', descripcion='Delegado', tipo_rol='user')
        rol_delegado.permisos.add(permiso.objects.get(codigo='desempeno.adjust'))
        UserRole.objects.create(user=delegado, rol=rol_delegado)
        return delegado

    def test_crea_ajuste_en_periodo_vigente_y_actualiza_cumplimiento(self):
        url = reverse('crear_reconocimiento', args=[self.funcionario.pk])

        respuesta = self.client.post(url, {
            'tipo': Reconocimiento.TIPO_FELICITACION,
            'valor': '5.00',
            'motivo': 'Reconocimiento por gestión destacada',
            'efecto': 'Se suma al resultado final del período.',
        })

        self.assertEqual(respuesta.status_code, 302)
        ajuste = Reconocimiento.objects.get(funcionario=self.funcionario)
        self.assertEqual(ajuste.periodo, self.periodo)
        self.assertEqual(ajuste.fecha, timezone.localdate())
        self.assertEqual(ajuste.registrado_por, self.admin)
        self.assertEqual(ajuste.efecto, 'Se suma al resultado final del período.')

        detalle = self.client.get(reverse('ficha_personal_detalle', args=[self.funcionario.pk]))
        self.assertEqual(detalle.status_code, 200)
        self.assertEqual(detalle.context['cumplimiento'], 5.0)

    def test_form_valida_limite_signo_y_descripcion(self):
        datos = {
            'tipo': Reconocimiento.TIPO_FELICITACION,
            'valor': '5.01',
            'motivo': 'Motivo verificable',
            'efecto': 'Efecto esperado',
        }
        form = ReconocimientoForm(data=datos)
        self.assertFalse(form.is_valid())
        self.assertIn('valor', form.errors)

        datos['tipo'] = Reconocimiento.TIPO_PENALIZACION
        datos['valor'] = '5'
        form = ReconocimientoForm(data=datos)
        self.assertFalse(form.is_valid())
        self.assertIn('valor', form.errors)

        datos['valor'] = '-5'
        self.assertTrue(ReconocimientoForm(data=datos).is_valid())

    def test_reversion_conserva_el_registro_y_resta_el_efecto(self):
        ajuste = Reconocimiento.objects.create(
            funcionario=self.funcionario,
            periodo=self.periodo,
            tipo=Reconocimiento.TIPO_FELICITACION,
            valor=Decimal('5'),
            motivo='Motivo de prueba',
            efecto='Efecto de prueba',
            fecha=timezone.localdate(),
            registrado_por=self.admin,
        )
        url = reverse('revertir_reconocimiento', args=[self.funcionario.pk, ajuste.pk])

        respuesta_formulario = self.client.get(url)
        self.assertEqual(respuesta_formulario.status_code, 200)
        respuesta = self.client.post(url, {'motivo': 'Registro duplicado'})

        self.assertEqual(respuesta.status_code, 302)
        ajuste.refresh_from_db()
        self.assertIsNotNone(ajuste.revertido_en)
        self.assertEqual(ajuste.revertido_por, self.admin)
        self.assertEqual(ajuste.motivo_reversion, 'Registro duplicado')
        self.assertEqual(Reconocimiento.objects.filter(pk=ajuste.pk).count(), 1)
        fecha_reversion = ajuste.revertido_en
        respuesta_duplicada = self.client.post(url, {'motivo': 'Intento repetido'})
        self.assertEqual(respuesta_duplicada.status_code, 302)
        ajuste.refresh_from_db()
        self.assertEqual(ajuste.revertido_en, fecha_reversion)
        self.assertEqual(ajuste.motivo_reversion, 'Registro duplicado')
        detalle = self.client.get(reverse('ficha_personal_detalle', args=[self.funcionario.pk]))
        self.assertEqual(detalle.context['cumplimiento'], 0.0)

    def test_usuario_sin_permiso_especifico_no_puede_ajustar(self):
        editor = User.objects.create_user(
            username='editorreconocimientos', email='editorreconocimientos@example.org',
            password='Municipal@2026Segura',
        )
        editor.security_profile.correo_verificado = True
        editor.security_profile.save(update_fields=['correo_verificado'])
        editor_role = rol.objects.create(nombre='Editor sin ajuste', descripcion='Solo edición')
        editor_role.permisos.add(permiso.objects.get(codigo='desempeno.edit'))
        UserRole.objects.create(user=editor, rol=editor_role)
        self.client.force_login(editor)

        respuesta = self.client.post(
            reverse('crear_reconocimiento', args=[self.funcionario.pk]),
            {
                'tipo': Reconocimiento.TIPO_FELICITACION,
                'valor': '1',
                'motivo': 'No autorizado',
                'efecto': 'No debe registrarse',
            },
        )

        self.assertEqual(respuesta.status_code, 403)
        self.assertFalse(Reconocimiento.objects.filter(funcionario=self.funcionario).exists())

    def test_delegado_puede_ajustar_a_funcionario_de_su_delegacion(self):
        delegado = self._crear_delegado()
        self.client.force_login(delegado)

        respuesta = self.client.post(
            reverse('crear_reconocimiento', args=[self.funcionario.pk]),
            {
                'tipo': Reconocimiento.TIPO_PENALIZACION,
                'valor': '-2.5',
                'motivo': 'Incumplimiento justificado',
                'efecto': 'Disminuye en 2.5 puntos porcentuales el cumplimiento final.',
            },
        )

        self.assertEqual(respuesta.status_code, 302)
        ajuste = Reconocimiento.objects.get(funcionario=self.funcionario)
        self.assertEqual(ajuste.registrado_por, delegado)
        self.assertEqual(ajuste.valor, Decimal('-2.50'))

    def test_delegado_no_puede_ajustar_funcionario_de_otra_delegacion(self):
        delegado = self._crear_delegado()
        otra_delegacion = Delegacion.objects.create(
            nombre='Otra delegación reconocimientos', encargado='Encargado',
            direccion='Calle Otra 1', tipo=Delegacion.TIPO_URBANA,
        )
        otra_cuenta = User.objects.create_user(
            username='otrafuncionaria', email='otrafuncionaria@example.org',
            password='Municipal@2026Segura',
        )
        otra_cuenta.security_profile.delegacion = otra_delegacion
        otra_cuenta.security_profile.save(update_fields=['delegacion'])
        otro_funcionario = Funcionario.objects.create(
            nombre='Otra Funcionaria', cargo='Funcionario', cuenta=otra_cuenta,
            delegacion=otra_delegacion,
        )
        self.client.force_login(delegado)

        respuesta = self.client.post(
            reverse('crear_reconocimiento', args=[otro_funcionario.pk]),
            {
                'tipo': Reconocimiento.TIPO_FELICITACION,
                'valor': '1',
                'motivo': 'No autorizado',
                'efecto': 'No debe registrarse',
            },
        )

        self.assertEqual(respuesta.status_code, 404)
        self.assertFalse(Reconocimiento.objects.filter(funcionario=otro_funcionario).exists())


class MiHistorialPeriodosTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación historial personal', encargado='Ana Historial',
            direccion='Calle Historial 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.usuario = User.objects.create_user(
            username='usuariohistorial', email='usuariohistorial@example.org',
            password='Municipal@2026Segura',
        )
        self.usuario.security_profile.correo_verificado = True
        self.usuario.security_profile.delegacion = self.delegacion
        self.usuario.security_profile.save(update_fields=['correo_verificado', 'delegacion'])
        rol_historial = rol.objects.create(nombre='Rol historial personal', descripcion='Consulta desempeño')
        rol_historial.permisos.add(permiso.objects.get(codigo='desempeno.view'))
        UserRole.objects.create(user=self.usuario, rol=rol_historial)
        self.funcionario = Funcionario.objects.create(
            nombre='Funcionario Historial', cargo='Funcionario', cuenta=self.usuario,
            delegacion=self.delegacion,
        )
        self.snapshot = RendimientoPeriodoSnapshot.objects.create(
            funcionario=self.funcionario,
            funcionario_nombre=self.funcionario.nombre,
            funcionario_cargo=self.funcionario.cargo,
            delegacion_nombre=self.delegacion.nombre,
            periodo_nombre='Período histórico personal',
            fecha_inicio=timezone.localdate() - timedelta(days=40),
            fecha_cierre=timezone.localdate() - timedelta(days=10),
            maximo_computable=150,
            cumplimiento_items=40,
            ajustes_total=2,
            cumplimiento_total=42,
            semaforo_esperado=50,
            semaforo_estado='ÁMBAR',
            semaforo_color='warning',
            detalle_operativo_congelado=True,
        )
        self.client.force_login(self.usuario)

    def test_tablero_enlaza_a_historial_personal(self):
        respuesta = self.client.get(reverse('mi_tablero'))

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, reverse('mi_historial_periodos'))

    def test_historial_muestra_snapshot_del_usuario_autenticado(self):
        CompromisoDesempenoSnapshot.objects.create(
            snapshot=self.snapshot,
            compromiso_id_origen=42,
            vecino='Vecina histórica',
            descripcion='Mantención de luminaria',
            estado='En Proceso',
            fecha_compromiso=timezone.localdate() - timedelta(days=12),
        )
        EvidenciaDesempenoSnapshot.objects.create(
            snapshot=self.snapshot,
            evidencia_id_origen=77,
            codigo='EVI-HIST-77',
            titulo='Fotografía de luminaria',
            estado='Aceptada',
            fecha=timezone.localdate() - timedelta(days=13),
            item_nombre='Mantenciones',
        )

        respuesta = self.client.get(reverse('mi_historial_periodos'))

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context['snapshot'], self.snapshot)
        self.assertContains(respuesta, 'Período histórico personal')
        self.assertContains(respuesta, 'ÁMBAR')
        self.assertContains(respuesta, 'Mantención de luminaria')
        self.assertContains(respuesta, 'Fotografía de luminaria')

    def test_no_permite_seleccionar_snapshot_de_otro_funcionario(self):
        otra_cuenta = User.objects.create_user(
            username='otrohisto', email='otrohisto@example.org', password='Municipal@2026Segura',
        )
        otro_funcionario = Funcionario.objects.create(
            nombre='Otro funcionario', cargo='Funcionario', delegacion=self.delegacion,
            cuenta=otra_cuenta,
        )
        snapshot_ajeno = RendimientoPeriodoSnapshot.objects.create(
            funcionario=otro_funcionario,
            funcionario_nombre=otro_funcionario.nombre,
            funcionario_cargo=otro_funcionario.cargo,
            delegacion_nombre=self.delegacion.nombre,
            periodo_nombre='Período ajeno',
            fecha_inicio=timezone.localdate() - timedelta(days=70),
            fecha_cierre=timezone.localdate() - timedelta(days=50),
            maximo_computable=150,
            cumplimiento_items=99,
            ajustes_total=0,
            cumplimiento_total=99,
        )

        respuesta = self.client.get(reverse('mi_historial_periodos'), {'periodo': snapshot_ajeno.pk})

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context['snapshot'], self.snapshot)
        self.assertNotContains(respuesta, 'Período ajeno')

    def test_muestra_mensaje_si_no_existen_snapshots(self):
        RendimientoPeriodoSnapshot.objects.filter(funcionario=self.funcionario).delete()

        respuesta = self.client.get(reverse('mi_historial_periodos'))

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'No existen períodos pasados con snapshot para consultar.')


class TableroDelegacionPaginacionTests(TestCase):
    def setUp(self):
        delegacion = Delegacion.objects.create(
            nombre='Delegación tablero paginado', encargado='Ana Tablero',
            direccion='Calle Tablero 1', tipo=Delegacion.TIPO_URBANA,
        )
        admin = User.objects.create_superuser(
            username='admintableropaginado', email='admintableropaginado@example.org',
            password='Municipal@2026Segura',
        )
        admin.security_profile.correo_verificado = True
        admin.security_profile.save(update_fields=['correo_verificado'])
        hoy = timezone.localdate()
        Periodo.objects.create(
            nombre='Período de paginación', fecha_inicio=hoy, fecha_fin=hoy + timedelta(days=10),
            estado=Periodo.ESTADO_ACTIVO,
        ).delegaciones.add(delegacion)
        funcionarios = [
            Funcionario(
                nombre=f'Funcionario Rezago {indice:02}',
                cargo='Funcionario', delegacion=delegacion,
                meta_trimestre=100, avance_actual=0,
            )
            for indice in range(20)
        ]
        funcionarios.extend(
            Funcionario(
                nombre=f'Funcionario Cumplido {indice:02}',
                cargo='Funcionario', delegacion=delegacion,
                meta_trimestre=100, avance_actual=100,
            )
            for indice in range(2)
        )
        Funcionario.objects.bulk_create(funcionarios)
        self.client.force_login(admin)

    def test_paginadores_independientes_y_paneles_conservan_estado(self):
        respuesta = self.client.get(reverse('tablero_delegacion'), {
            'q': 'Funcionario',
            'panel_rezago': '1',
            'panel_funcionarios': '1',
            'page_rezago': '2',
            'per_page_rezago': '10',
            'page_funcionarios': '1',
            'per_page_funcionarios': '25',
        })

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context['total_rezago'], 20)
        self.assertEqual(respuesta.context['total_funcionarios'], 22)
        self.assertEqual(respuesta.context['page_obj_rezago'].number, 2)
        self.assertEqual(respuesta.context['page_obj_rezago'].paginator.per_page, 10)
        self.assertEqual(respuesta.context['page_obj_funcionarios'].number, 1)
        self.assertEqual(respuesta.context['page_obj_funcionarios'].paginator.per_page, 25)
        self.assertTrue(respuesta.context['rezago_abierto'])
        self.assertTrue(respuesta.context['funcionarios_abierto'])
        self.assertContains(respuesta, 'name="page_rezago"')
        self.assertContains(respuesta, 'name="page_funcionarios"')
        self.assertContains(respuesta, 'name="per_page_rezago"')
        self.assertContains(respuesta, 'name="per_page_funcionarios"')
        self.assertContains(respuesta, 'panel_rezago=1')
        self.assertContains(respuesta, 'panel_funcionarios=1')

        alternar_rezago = self.client.get(reverse('tablero_delegacion'), {
            'panel_rezago': '1', 'panel_funcionarios': '1', 'page_funcionarios': '2',
        })
        self.assertIn('panel_funcionarios=1', alternar_rezago.context['url_toggle_rezago'])
        self.assertNotIn('panel_rezago=1', alternar_rezago.context['url_toggle_rezago'])
        self.assertIn('panel_rezago=1', alternar_rezago.context['url_toggle_funcionarios'])


class TableroDelegacionIndicadoresTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación indicadores', encargado='Ana Indicadores',
            direccion='Calle Indicadores 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.admin = User.objects.create_superuser(
            username='adminindicadores', email='adminindicadores@example.org',
            password='Municipal@2026Segura',
        )
        self.admin.security_profile.correo_verificado = True
        self.admin.security_profile.save(update_fields=['correo_verificado'])
        hoy = timezone.localdate()
        self.periodo = Periodo.objects.create(
            nombre='Período indicadores',
            fecha_inicio=hoy - timedelta(days=2),
            fecha_fin=hoy + timedelta(days=2),
        )
        self.periodo.delegaciones.add(self.delegacion)
        self.funcionario_bajo = self._crear_funcionario('Funcionario Bajo', 20)
        self.funcionario_alto = self._crear_funcionario('Funcionario Alto', 80)
        self.funcionario_sin_items = self._crear_funcionario('Funcionario Sin Items', None)
        self.client.force_login(self.admin)

    def _crear_funcionario(self, nombre, avance):
        funcionario = Funcionario.objects.create(
            nombre=nombre, cargo='Funcionario', delegacion=self.delegacion,
        )
        if avance is not None:
            ItemDesempeno.objects.create(
                funcionario=funcionario,
                nombre=f'Meta {nombre}',
                meta=100,
                avance=avance,
                ponderador=100,
            )
        return funcionario

    def _crear_delegado(self):
        delegado = User.objects.create_user(
            username='delegadoindicadores', email='delegadoindicadores@example.org',
            password='Municipal@2026Segura',
        )
        delegado.security_profile.correo_verificado = True
        delegado.security_profile.delegacion = self.delegacion
        delegado.security_profile.save(update_fields=['correo_verificado', 'delegacion'])
        rol_delegado = rol.objects.create(nombre='Delegado indicadores', descripcion='Vista acotada')
        rol_delegado.permisos.add(permiso.objects.get(codigo='desempeno.view'))
        UserRole.objects.create(user=delegado, rol=rol_delegado)
        return delegado

    def test_modal_comparte_metricas_y_muestra_solo_las_metas_propias(self):
        delegado = self._crear_delegado()
        self.funcionario_bajo.cuenta = delegado
        self.funcionario_bajo.save(update_fields=['cuenta'])
        self.client.force_login(delegado)
        tablero = self.client.get(reverse('tablero_delegacion'))
        personal = self.client.get(reverse('mi_tablero'))
        modal = self.client.get(reverse('modal_periodo_actual'))

        self.assertContains(tablero, 'data-periodo-actual-url')
        self.assertContains(modal, '<h3 class="h5">Período indicadores</h3>', html=True)
        self.assertContains(modal, self.periodo.fecha_inicio.strftime('%d/%m/%Y'))
        self.assertContains(modal, self.periodo.fecha_fin.strftime('%d/%m/%Y'))
        self.assertContains(modal, '<dd class="col-4 text-end">2</dd>', html=True)
        self.assertNotContains(modal, 'No hay un trimestre vigente en el calendario.')
        self.assertEqual(modal.context['desempeno'], personal.context['desempeno'])
        self.assertEqual(
            modal.context['cumplimiento_total_delegacion'],
            tablero.context['cumplimiento_total_delegacion'],
        )
        self.assertContains(modal, 'Meta Funcionario Bajo')
        self.assertNotContains(modal, 'Meta Funcionario Alto')

    def test_modal_devuelve_404_si_el_periodo_se_cierra(self):
        self.client.force_login(self._crear_delegado())
        self.assertContains(self.client.get(reverse('mi_tablero')), 'data-periodo-actual-url')
        self.periodo.estado = Periodo.ESTADO_CERRADO
        self.periodo.save(update_fields=['estado'])

        self.assertEqual(self.client.get(reverse('modal_periodo_actual')).status_code, 404)
        self.assertNotContains(self.client.get(reverse('mi_tablero')), 'data-periodo-actual-url')

    def test_modal_muestra_las_fechas_efectivas_de_la_programacion_activa(self):
        self.client.force_login(self._crear_delegado())
        hoy = timezone.localdate()
        fin = hoy + timedelta(days=15)
        ProgramacionPeriodo.objects.create(
            periodo=self.periodo, delegacion=self.delegacion,
            instancia=InstanciaProgramacion.objects.create(periodo=self.periodo, numero=1),
            fecha_inicio=self.periodo.fecha_inicio, fecha_fin=fin,
            inicio_real=hoy, estado=ProgramacionPeriodo.ESTADO_ACTIVO,
        )

        modal = self.client.get(reverse('modal_periodo_actual'))
        self.assertContains(modal, hoy.strftime('%d/%m/%Y'))
        self.assertContains(modal, fin.strftime('%d/%m/%Y'))
        self.assertContains(modal, '<dd class="col-4 text-end">15</dd>', html=True)

    def test_modal_no_usa_el_periodo_programado_de_otra_delegacion(self):
        otra = Delegacion.objects.create(
            nombre='Delegación sin período', encargado='Encargada',
            direccion='Calle Prueba 2', tipo=Delegacion.TIPO_URBANA,
        )
        hoy = timezone.localdate()
        ProgramacionPeriodo.objects.create(
            periodo=self.periodo, delegacion=self.delegacion,
            instancia=InstanciaProgramacion.objects.create(periodo=self.periodo, numero=1),
            fecha_inicio=self.periodo.fecha_inicio, fecha_fin=self.periodo.fecha_fin,
            inicio_real=hoy, estado=ProgramacionPeriodo.ESTADO_ACTIVO,
        )
        sesion = self.client.session
        sesion['delegacion_activa_id'] = otra.pk
        sesion.save()

        self.assertEqual(self.client.get(reverse('modal_periodo_actual')).status_code, 404)
        self.assertNotContains(self.client.get(reverse('mi_tablero')), 'data-periodo-actual-url')

    def test_promedios_separados_excluyen_sin_items_y_no_cambian_con_busqueda(self):
        url = reverse('tablero_delegacion')

        respuesta = self.client.get(url)
        respuesta_filtrada = self.client.get(url, {'q': 'Funcionario Bajo'})

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context['promedio_avance_diario'], 60.0)
        self.assertEqual(respuesta.context['cumplimiento_total_delegacion'], 50.0)
        self.assertEqual(respuesta.context['funcionarios_indicadores'], 2)
        self.assertEqual(respuesta_filtrada.context['promedio_avance_diario'], 60.0)
        self.assertEqual(respuesta_filtrada.context['cumplimiento_total_delegacion'], 50.0)
        self.assertEqual(respuesta_filtrada.context['total_funcionarios'], 1)

    def test_sin_periodo_muestra_funcionarios_sin_metricas(self):
        self.periodo.estado = Periodo.ESTADO_INACTIVO
        self.periodo.save(update_fields=['estado'])
        respuesta = self.client.get(reverse('tablero_delegacion'), {'panel_funcionarios': '1'})
        self.assertContains(respuesta, 'Sin período activo', count=2)
        self.assertContains(respuesta, 'N/A', count=12)
        self.assertEqual(respuesta.context['total_rezago'], 0)

    def test_muestra_sin_base_cuando_no_hay_funcionarios_elegibles(self):
        ItemDesempeno.objects.all().delete()

        respuesta = self.client.get(reverse('tablero_delegacion'))

        self.assertIsNone(respuesta.context['promedio_avance_diario'])
        self.assertIsNone(respuesta.context['cumplimiento_total_delegacion'])
        self.assertContains(respuesta, 'Promedio de avance diario')
        self.assertContains(respuesta, 'Cumplimiento total de la delegación')
        self.assertContains(respuesta, '—')

    def test_administrador_y_delegado_ven_solo_la_delegacion_seleccionada(self):
        otra_delegacion = Delegacion.objects.create(
            nombre='Otra delegación indicadores', encargado='Encargado',
            direccion='Calle Otra 1', tipo=Delegacion.TIPO_URBANA,
        )
        hoy = timezone.localdate()
        otro_periodo = Periodo.objects.create(
            nombre='Período otra delegación',
            fecha_inicio=hoy - timedelta(days=2),
            fecha_fin=hoy + timedelta(days=2),
        )
        otro_periodo.delegaciones.add(otra_delegacion)
        otro_funcionario = Funcionario.objects.create(
            nombre='Funcionario Otra Delegación', cargo='Funcionario', delegacion=otra_delegacion,
            meta_trimestre=100,
        )
        ItemDesempeno.objects.create(
            funcionario=otro_funcionario, nombre='Meta otra delegación', meta=100, avance=0, ponderador=100,
        )

        respuesta_global = self.client.get(reverse('tablero_delegacion'))
        self.assertEqual(respuesta_global.context['total_funcionarios'], 3)
        self.assertEqual(respuesta_global.context['cumplimiento_total_delegacion'], 50.0)

        self.client.force_login(self._crear_delegado())
        respuesta_delegado = self.client.get(reverse('tablero_delegacion'))
        self.assertEqual(respuesta_delegado.context['total_funcionarios'], 3)
        self.assertEqual(respuesta_delegado.context['cumplimiento_total_delegacion'], 50.0)
        self.assertNotContains(respuesta_delegado, 'Funcionario Otra Delegación')


class MetricasRegistrosFuncionarioTests(TestCase):
    def setUp(self):
        from ActividadesApp.models import Actividad
        from atencion_social.models import AtencionCaso, CasoSocial
        from agenda_colectiva.models import Compromiso

        self.Actividad = Actividad
        self.AtencionCaso = AtencionCaso
        self.CasoSocial = CasoSocial
        self.Compromiso = Compromiso
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación métricas registro', encargado='Ana Métricas',
            direccion='Calle Métricas 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.admin = User.objects.create_superuser(
            username='adminmetricasregistros', email='adminmetricasregistros@example.org',
            password='Municipal@2026Segura',
        )
        self.admin.security_profile.correo_verificado = True
        self.admin.security_profile.save(update_fields=['correo_verificado'])
        self.autor = User.objects.create_user(
            username='autorregistros', email='autorregistros@example.org',
            password='Municipal@2026Segura',
        )
        self.autor.security_profile.delegacion = self.delegacion
        self.autor.security_profile.save(update_fields=['delegacion'])
        self.otro_usuario = User.objects.create_user(
            username='otroresponsable', email='otroresponsable@example.org',
            password='Municipal@2026Segura',
        )
        self.funcionario = Funcionario.objects.create(
            nombre='Funcionario Autor', cargo='Funcionario', cuenta=self.autor,
            delegacion=self.delegacion,
        )
        self.autor.date_joined = timezone.now() - timedelta(days=9)
        self.autor.save(update_fields=['date_joined'])
        self.client.force_login(self.admin)

    def test_suma_fuentes_por_autor_y_calcula_fecha_dias_y_promedio_vitalicio(self):
        ahora = timezone.now()
        actividad = self.Actividad.objects.create(
            cuenta=self.autor,
            funcionario=self.funcionario,
            fecha=timezone.localdate() - timedelta(days=5),
            descripcion='Actividad rechazada que igualmente cuenta como registro',
            contacto='Vecino Actividad',
            telefono='+56911112222',
            estado=self.Actividad.ESTADO_RECHAZADA,
        )
        self.Actividad.objects.filter(pk=actividad.pk).update(creado_en=ahora - timedelta(days=5))

        compromiso_creado_por_funcionario = self.Compromiso.objects.create(
            vecino='Vecino compromiso propio',
            telefono='+56911112223',
            territorio=self.delegacion,
            descripcion='Creado por el funcionario, asignado a otra cuenta',
            fecha_compromiso=timezone.localdate(),
            responsable=self.otro_usuario,
            creado_por=self.autor,
            estado=self.Compromiso.ESTADO_PENDIENTE,
        )
        self.Compromiso.objects.filter(pk=compromiso_creado_por_funcionario.pk).update(
            creado_en=ahora - timedelta(days=2),
        )
        compromiso_solo_asignado = self.Compromiso.objects.create(
            vecino='Vecino compromiso ajeno',
            telefono='+56911112224',
            territorio=self.delegacion,
            descripcion='Asignado al funcionario, creado por otra cuenta',
            fecha_compromiso=timezone.localdate(),
            responsable=self.autor,
            creado_por=self.otro_usuario,
        )
        self.Compromiso.objects.filter(pk=compromiso_solo_asignado.pk).update(
            creado_en=ahora - timedelta(days=1),
        )
        compromiso_sin_autor = self.Compromiso.objects.create(
            vecino='Vecino sin autor histórico',
            telefono='+56911112226',
            territorio=self.delegacion,
            descripcion='Registro histórico sin autor verificable',
            fecha_compromiso=timezone.localdate(),
            responsable=self.autor,
        )
        self.Compromiso.objects.filter(pk=compromiso_sin_autor.pk).update(
            creado_en=ahora,
        )

        caso = self.CasoSocial.objects.create(
            rut_vecino='12345678-5',
            nombre_vecino='Beneficiaria Social',
            direccion='Calle Social 1',
            telefono='+56911112225',
            delegacion=self.delegacion,
            creado_por=self.otro_usuario,
        )
        gestion = self.AtencionCaso.objects.create(
            caso=caso,
            etapa=1,
            fecha=timezone.localdate(),
            servicio='Gestión social registrada',
            observacion='Registro de seguimiento social',
            resultado=self.AtencionCaso.RESULTADO_PENDIENTE,
            registrado_por=self.autor,
        )
        self.AtencionCaso.objects.filter(pk=gestion.pk).update(creado_en=ahora - timedelta(days=1))

        respuesta = self.client.get(reverse('ficha_personal_detalle', args=[self.funcionario.pk]))
        ultimo_registro = ahora - timedelta(days=1)
        dias_desde_ultimo_registro = (
            timezone.localdate() - timezone.localtime(ultimo_registro).date()
        ).days
        dias_desde_creacion = (
            timezone.localdate() - timezone.localtime(self.autor.date_joined).date()
        ).days + 1

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context['total_registros'], 3)
        self.assertEqual(respuesta.context['fecha_ultimo_registro'], ultimo_registro)
        self.assertEqual(respuesta.context['dias_desde_ultimo_registro'], dias_desde_ultimo_registro)
        self.assertEqual(respuesta.context['promedio_diario'], round(3 / dias_desde_creacion, 2))
        self.assertContains(respuesta, 'Días desde el último registro:')
        self.assertContains(respuesta, 'Promedio diario:')


class VincularFuncionariosCommandTests(TestCase):
    """El comando deja las fichas alineadas con las cuentas de acceso del sistema."""

    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Fichas', encargado='Ana Fichas', direccion='Calle Fichas 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.cargo = rol.objects.create(nombre='Funcionario ficha', descripcion='Para test')
        self.user = User.objects.create_user(
            username='fichauser', email='ficha@example.org',
            first_name='Luis', last_name='Fuentes', password='Municipal@2026Segura',
        )
        perfil = self.user.security_profile
        perfil.delegacion = self.delegacion
        perfil.save(update_fields=['delegacion'])
        UserRole.objects.create(user=self.user, rol=self.cargo)

    def test_crea_la_ficha_de_cada_cuenta_y_es_idempotente(self):
        call_command('vincular_funcionarios', stdout=StringIO())
        funcionario = Funcionario.objects.get(cuenta=self.user)
        self.assertEqual(funcionario.nombre, 'Luis Fuentes')
        self.assertEqual(funcionario.cargo, self.cargo.nombre)
        self.assertEqual(funcionario.delegacion, self.delegacion)

        call_command('vincular_funcionarios', stdout=StringIO())
        self.assertEqual(Funcionario.objects.filter(cuenta=self.user).count(), 1)

    def test_enlaza_una_ficha_huerfana_del_mismo_nombre(self):
        huerfana = Funcionario.objects.create(
            nombre='Luis Fuentes', cargo='Profesional', delegacion=self.delegacion,
        )
        call_command('vincular_funcionarios', stdout=StringIO())

        huerfana.refresh_from_db()
        self.assertEqual(huerfana.cuenta, self.user)
        self.assertEqual(Funcionario.objects.count(), 1)


class FichaDesempenoCrudTests(TestCase):
    """Punto 33: las fichas se crean y editan desde la propia aplicación."""

    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Crud Fichas', encargado='Ana Crud', direccion='Calle Crud 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.user = User.objects.create_user(
            username='crudfichas', email='crudfichas@example.org', password='Municipal@2026Segura',
        )
        perfil = self.user.security_profile
        perfil.correo_verificado = True
        perfil.delegacion = self.delegacion
        perfil.save(update_fields=['correo_verificado', 'delegacion'])
        cargo = rol.objects.create(nombre='Encargado fichas', descripcion='Gestiona fichas')
        cargo.permisos.add(*permiso.objects.filter(codigo__in=[
            'desempeno.view', 'desempeno.create', 'desempeno.edit', 'desempeno.delete',
        ]))
        UserRole.objects.create(user=self.user, rol=cargo)
        self.client.force_login(self.user)

        self.cuenta = User.objects.create_user(
            username='cuentaficha', email='cuentaficha@example.org',
            first_name='Rosa', last_name='Vega', password='Municipal@2026Segura',
        )
        self.cuenta.security_profile.delegacion = self.delegacion
        self.cuenta.security_profile.save(update_fields=['delegacion'])

    def test_crud_manual_de_fichas_no_esta_disponible(self):
        rutas = [
            '/desempeno/personal/crear/',
            f'/desempeno/personal/{self.cuenta.pk}/editar/',
            f'/desempeno/personal/{self.cuenta.pk}/eliminar/',
        ]
        for ruta in rutas:
            with self.subTest(ruta=ruta):
                respuesta = self.client.post(ruta)
                self.assertEqual(respuesta.status_code, 404)

    def test_detalle_enlaza_y_muestra_snapshot_historico(self):
        funcionario = Funcionario.objects.create(
            nombre='Rosa Vega', cargo='Profesional', delegacion=self.delegacion, cuenta=self.cuenta,
        )
        fecha_inicio = timezone.localdate() - timedelta(days=40)
        fecha_cierre = timezone.localdate() - timedelta(days=10)
        periodo = Periodo.objects.create(
            nombre='Período histórico ficha',
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_cierre,
            estado=Periodo.ESTADO_CERRADO,
            maximo_computable=120,
        )
        periodo.delegaciones.add(self.delegacion)
        instancia = InstanciaProgramacion.objects.create(periodo=periodo, numero=1)
        programacion = ProgramacionPeriodo.objects.create(
            periodo=periodo,
            instancia=instancia,
            delegacion=self.delegacion,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_cierre,
            estado=ProgramacionPeriodo.ESTADO_CERRADO,
            inicio_real=fecha_inicio,
            cierre_real=fecha_cierre,
        )
        snapshot = RendimientoPeriodoSnapshot.objects.create(
            programacion=programacion,
            funcionario=funcionario,
            funcionario_nombre=funcionario.nombre,
            funcionario_cargo=funcionario.cargo,
            delegacion_nombre=self.delegacion.nombre,
            periodo_nombre=periodo.nombre,
            fecha_inicio=fecha_inicio,
            fecha_cierre=fecha_cierre,
            maximo_computable=120,
            cumplimiento_items=55,
            ajustes_total=-5,
            cumplimiento_total=50,
        )
        ItemDesempenoSnapshot.objects.create(
            snapshot=snapshot,
            nombre='Meta de archivo histórico',
            meta=10,
            avance=5,
            ponderador=100,
            activo=True,
            porcentaje_cumplimiento=50,
            resultado_ponderado=55,
        )
        AjusteDesempenoSnapshot.objects.create(
            snapshot=snapshot,
            tipo='Penalización',
            valor=-5,
            motivo='Ajuste de prueba',
            fecha=fecha_cierre,
        )

        detalle = self.client.get(reverse('ficha_personal_detalle', args=[funcionario.pk]))
        historico = self.client.get(reverse('ficha_personal_historial', args=[funcionario.pk]))

        self.assertEqual(detalle.status_code, 200)
        self.assertContains(detalle, reverse('ficha_personal_historial', args=[funcionario.pk]))
        self.assertEqual(historico.status_code, 200)
        self.assertContains(historico, 'Meta de archivo histórico')
        self.assertContains(historico, 'Ajuste de prueba')
        self.assertEqual(historico.context['snapshot'].maximo_computable, Decimal('120.00'))
        self.assertEqual(
            historico.context['snapshot'].items.get().porcentaje_cumplimiento,
            Decimal('50.00'),
        )

    def test_historial_no_muestra_funcionario_de_otra_delegacion(self):
        otra_delegacion = Delegacion.objects.create(
            nombre='Otra delegación histórica',
            encargado='Encargado',
            direccion='Calle 2',
            tipo=Delegacion.TIPO_URBANA,
        )
        funcionario = Funcionario.objects.create(
            nombre='Funcionario externo', cargo='Profesional', delegacion=otra_delegacion,
        )
        RendimientoPeriodoSnapshot.objects.create(
            funcionario=funcionario,
            funcionario_nombre=funcionario.nombre,
            funcionario_cargo=funcionario.cargo,
            delegacion_nombre=otra_delegacion.nombre,
            periodo_nombre='Histórico externo',
            fecha_inicio=timezone.localdate() - timedelta(days=20),
            fecha_cierre=timezone.localdate() - timedelta(days=1),
            maximo_computable=100,
            cumplimiento_items=0,
            ajustes_total=0,
            cumplimiento_total=0,
        )

        respuesta = self.client.get(reverse('ficha_personal_historial', args=[funcionario.pk]))

        self.assertEqual(respuesta.status_code, 404)


class ItemDesempenoCrudTests(TestCase):
    """CRUD de los ítems de medición dentro de la ficha de desempeño."""

    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Ítems', encargado='Ana Ítems', direccion='Calle Ítems 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.user = User.objects.create_user(
            username='itemsuser', email='items@example.org', password='Municipal@2026Segura',
        )
        perfil = self.user.security_profile
        perfil.correo_verificado = True
        perfil.delegacion = self.delegacion
        perfil.save(update_fields=['correo_verificado', 'delegacion'])
        cargo = rol.objects.create(nombre='Gestor ítems', descripcion='Gestiona ítems')
        cargo.permisos.add(*permiso.objects.filter(codigo__in=[
            'desempeno.view', 'desempeno.create', 'desempeno.edit', 'desempeno.delete',
        ]))
        UserRole.objects.create(user=self.user, rol=cargo)
        self.client.force_login(self.user)

        self.funcionario = Funcionario.objects.create(
            nombre='Rosa Vega', cargo='Profesional', delegacion=self.delegacion,
        )

    def test_crear_item(self):
        respuesta = self.client.post(reverse('crear_item_desempeno', args=[self.funcionario.pk]), {
            'nombre': 'Atenciones vecinales', 'meta': 10, 'avance': 2, 'ponderador': 50,
        })
        self.assertEqual(respuesta.status_code, 302)
        item = ItemDesempeno.objects.get()
        self.assertEqual(item.funcionario, self.funcionario)
        self.assertEqual(item.nombre, 'Atenciones vecinales')

    def test_editar_item(self):
        item = ItemDesempeno.objects.create(
            funcionario=self.funcionario, nombre='Base', meta=5, avance=1, ponderador=100,
        )
        respuesta = self.client.post(
            reverse('editar_item_desempeno', args=[self.funcionario.pk, item.pk]),
            {'nombre': 'Base actualizada', 'meta': 8, 'avance': 3, 'ponderador': 100},
        )
        self.assertEqual(respuesta.status_code, 302)
        item.refresh_from_db()
        self.assertEqual(item.nombre, 'Base actualizada')
        self.assertEqual(item.meta, 8)

    def test_eliminar_item(self):
        item = ItemDesempeno.objects.create(
            funcionario=self.funcionario, nombre='Borrar', meta=1, avance=0, ponderador=100,
        )
        respuesta = self.client.post(
            reverse('eliminar_item_desempeno', args=[self.funcionario.pk, item.pk]),
        )
        self.assertEqual(respuesta.status_code, 302)
        self.assertFalse(ItemDesempeno.objects.filter(pk=item.pk).exists())

    def test_detalle_ficha_no_muestra_acciones_manuales_de_items(self):
        item = ItemDesempeno.objects.create(
            funcionario=self.funcionario, nombre='Meta configurada', meta=10, avance=2, ponderador=100,
        )

        respuesta = self.client.get(reverse('ficha_personal_detalle', args=[self.funcionario.pk]))

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Meta configurada')
        self.assertContains(respuesta, 'Volver a la Lista')
        self.assertNotContains(respuesta, 'Ingresar Nueva Actividad')
        self.assertNotContains(
            respuesta, reverse('crear_item_desempeno', args=[self.funcionario.pk]),
        )
        self.assertNotContains(
            respuesta, reverse('editar_item_desempeno', args=[self.funcionario.pk, item.pk]),
        )
        self.assertNotContains(
            respuesta, reverse('eliminar_item_desempeno', args=[self.funcionario.pk, item.pk]),
        )


class ActividadesModuloTests(TestCase):
    """El Registro de Actividades es un módulo propio con permiso actividades.*."""

    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Act', encargado='Ana Act', direccion='Calle Act 1',
            tipo=Delegacion.TIPO_URBANA,
        )

    def _usuario_con(self, codigos, username):
        user = User.objects.create_user(
            username=username, email=f'{username}@example.org', password='Municipal@2026Segura',
        )
        perfil = user.security_profile
        perfil.correo_verificado = True
        perfil.delegacion = self.delegacion
        perfil.save(update_fields=['correo_verificado', 'delegacion'])
        cargo = rol.objects.create(nombre=f'Cargo {username}', descripcion='test')
        cargo.permisos.add(*permiso.objects.filter(codigo__in=codigos))
        UserRole.objects.create(user=user, rol=cargo)
        return user

    def test_url_del_modulo(self):
        self.assertEqual(reverse('actividades_lista'), '/actividades/')

    def test_lista_con_permiso_actividades(self):
        self.client.force_login(self._usuario_con(['actividades.view'], 'veactividades'))
        respuesta = self.client.get(reverse('actividades_lista'))
        self.assertEqual(respuesta.status_code, 200)

    def test_lista_sin_permiso_deniega(self):
        self.client.force_login(self._usuario_con(['desempeno.view'], 'solodesempeno'))
        respuesta = self.client.get(reverse('actividades_lista'))
        self.assertEqual(respuesta.status_code, 403)

    def test_fichas_ya_no_enlaza_actividades(self):
        self.client.force_login(self._usuario_con(
            ['desempeno.view', 'desempeno.create', 'desempeno.edit', 'desempeno.delete'],
            'vefichas',
        ))
        respuesta = self.client.get(reverse('ficha_personal_lista'))
        self.assertNotContains(respuesta, '/actividades/')
        self.assertNotContains(respuesta, 'Crear ficha')
        self.assertNotContains(respuesta, 'Editar ficha')
        self.assertNotContains(respuesta, 'eliminar_funcionario')
