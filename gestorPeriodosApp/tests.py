from decimal import Decimal
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import CommandError
from django.core.management import call_command
from io import StringIO
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from unittest.mock import patch

from agenda_colectiva.models import Compromiso
from configurarMetasApp.models import ItemMeta, Periodo, periodo_en, periodo_vigente
from evidenciasApp.models import Evidencia
from ficha_desempeno.models import (
	AjusteDesempenoSnapshot,
	CompromisoDesempenoSnapshot,
	EvidenciaDesempenoSnapshot,
	Funcionario,
	ItemDesempeno,
	ItemDesempenoSnapshot,
	Reconocimiento,
	RendimientoPeriodoSnapshot,
	SemaforoAjuste,
)
from gestion_institucional.models import Delegacion
from rolCRUDApp.models import UserRole, rol
from .models import InstanciaProgramacion, ProgramacionPeriodo
from .services import (
	cancelar_programacion,
	cerrar_programacion,
	iniciar_programacion,
	procesar_programaciones,
)

User = get_user_model()


class ProgramacionPeriodoTests(TestCase):
	def setUp(self):
		hoy = timezone.localdate()
		self.hoy = hoy
		self.delegacion = Delegacion.objects.create(
			nombre='Delegación programada',
			encargado='Encargado',
			direccion='Calle 1',
			tipo=Delegacion.TIPO_URBANA,
		)
		self.usuario = User.objects.create_user(
			username='funcionario_programado',
			email='funcionario_programado@example.org',
			password='Municipal@2026Segura',
		)
		self.funcionario = Funcionario.objects.create(
			nombre='Funcionario Programado',
			cargo='Funcionario',
			cuenta=self.usuario,
			delegacion=self.delegacion,
		)
		self.rol = rol.objects.create(nombre='Rol programado', descripcion='Rol para pruebas')
		UserRole.objects.create(user=self.usuario, rol=self.rol)

	def crear_periodo(self, nombre, inicio, termino, estado=Periodo.ESTADO_INACTIVO):
		periodo = Periodo.objects.create(
			nombre=nombre,
			fecha_inicio=inicio,
			fecha_fin=termino,
			estado=estado,
		)
		periodo.delegaciones.add(self.delegacion)
		return periodo

	def crear_instancia(self, periodo):
		ultimo_numero = InstanciaProgramacion.objects.filter(
			periodo=periodo,
		).order_by('-numero').values_list('numero', flat=True).first() or 0
		return InstanciaProgramacion.objects.create(
			periodo=periodo,
			numero=ultimo_numero + 1,
		)

	def crear_programacion(
		self, periodo, inicio, termino, estado=ProgramacionPeriodo.ESTADO_PROGRAMADO,
		instancia=None,
	):
		instancia = instancia or self.crear_instancia(periodo)
		return ProgramacionPeriodo.objects.create(
			periodo=periodo,
			instancia=instancia,
			delegacion=self.delegacion,
			fecha_inicio=inicio,
			fecha_fin=termino,
			estado=estado,
			inicio_real=inicio if estado == ProgramacionPeriodo.ESTADO_ACTIVO else None,
		)

	def test_alta_de_delegacion_extiende_periodo_activo_y_aplica_items_por_territorio(self):
		from gestion_institucional.forms import DelegacionForm
		from .services import sincronizar_items_programacion

		periodo = self.crear_periodo('Período territorial', self.hoy, self.hoy + timedelta(days=10))
		origen = self.crear_programacion(
			periodo, periodo.fecha_inicio, periodo.fecha_fin, estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)
		comun = ItemMeta.objects.create(periodo=periodo, nombre='Meta común', meta=5, ponderacion=100)
		comun.roles.add(self.rol)
		form = DelegacionForm({
			'nombre': 'Nueva delegación', 'comuna': 'La Serena', 'tipo': Delegacion.TIPO_URBANA,
			'direccion': 'Calle Nueva 1', 'color': '#c62828',
		})
		self.assertTrue(form.is_valid(), form.errors)
		nueva = form.save()
		copia = ProgramacionPeriodo.objects.get(delegacion=nueva, instancia=origen.instancia)
		self.assertEqual(copia.estado, ProgramacionPeriodo.ESTADO_ACTIVO)
		self.assertEqual(copia.inicio_real, origen.inicio_real)
		self.assertIn(nueva, periodo.delegaciones.all())
		local = ItemMeta.objects.create(
			periodo=periodo, nombre='Meta territorial', meta=7, ponderacion=100, delegacion=self.delegacion,
		)
		local.roles.add(self.rol)
		sincronizar_items_programacion(origen)
		ficha = Funcionario.objects.create(
			nombre='Vecina nueva', cuenta=User.objects.create_user(username='ficha_nueva'), delegacion=nueva,
		)
		UserRole.objects.create(user=ficha.cuenta, rol=self.rol)
		sincronizar_items_programacion(copia)
		self.assertEqual(self.funcionario.items.get(estado=True).item_meta, local)
		self.assertEqual(ficha.items.get(estado=True).item_meta, comun)

	def test_reconcilia_delegacion_faltante_con_items_territoriales_identicos(self):
		hoy = self.hoy
		costanera = Delegacion.objects.create(nombre='Costanera', direccion='Avenida Costera')
		periodo = self.crear_periodo('Medición territorial', hoy, hoy + timedelta(days=10))
		origen = self.crear_programacion(periodo, hoy, periodo.fecha_fin, ProgramacionPeriodo.ESTADO_ACTIVO)
		for territorio in (self.delegacion, costanera):
			meta = ItemMeta.objects.create(
				periodo=periodo, delegacion=territorio, nombre='Meta idéntica', meta=10, ponderacion=100,
			)
			meta.roles.add(self.rol)
		cuenta = User.objects.create_user('ficha_costanera')
		UserRole.objects.create(user=cuenta, rol=self.rol)
		ficha = Funcionario.objects.create(nombre='Funcionario Costanera', cuenta=cuenta, delegacion=costanera)
		procesar_programaciones(hoy)
		destino = origen.instancia.programaciones.get(delegacion=costanera)
		item = ficha.items.get(programacion=destino)
		self.assertEqual(item.item_meta.delegacion, costanera)
		item.avance = 4
		item.save(update_fields=['avance'])
		costanera.activo = False
		costanera.save(update_fields=['activo'])
		procesar_programaciones(hoy)
		self.assertIsNone(periodo_vigente(delegacion=costanera))
		costanera.activo = True
		costanera.save(update_fields=['activo'])
		procesar_programaciones(hoy)
		item.refresh_from_db()
		self.assertEqual(item.avance, 4)
		self.assertEqual(origen.instancia.programaciones.filter(delegacion=costanera).count(), 1)

	def test_reactivacion_en_otro_periodo_hereda_solo_el_pendiente_del_territorio(self):
		from .services import sincronizar_items_programacion

		hoy = self.hoy
		otra = Delegacion.objects.create(nombre='Delegación vecina', direccion='Calle vecina')
		anterior = self.crear_periodo('Período medido antes de la pausa', hoy - timedelta(days=25), hoy - timedelta(days=15))
		origen = self.crear_programacion(anterior, anterior.fecha_inicio, anterior.fecha_fin, ProgramacionPeriodo.ESTADO_ACTIVO)
		for nombre in ('Meta pendiente', 'Meta completada'):
			meta = ItemMeta.objects.create(
				periodo=anterior, delegacion=self.delegacion, nombre=nombre, meta=10, ponderacion=50,
			)
			meta.roles.add(self.rol)
		sincronizar_items_programacion(origen)
		self.funcionario.items.filter(nombre='Meta pendiente').update(avance=3)
		self.funcionario.items.filter(nombre='Meta completada').update(avance=10)
		cerrar_programacion(origen, fecha=anterior.fecha_fin)
		self.delegacion.activo = False
		self.delegacion.save(update_fields=['activo'])

		nuevo = self.crear_periodo('Período después de la pausa', hoy - timedelta(days=2), hoy + timedelta(days=10))
		instancia = self.crear_instancia(nuevo)
		ProgramacionPeriodo.objects.create(
			periodo=nuevo, instancia=instancia, delegacion=otra, estado=ProgramacionPeriodo.ESTADO_ACTIVO,
			fecha_inicio=nuevo.fecha_inicio, inicio_real=nuevo.fecha_inicio, fecha_fin=nuevo.fecha_fin,
		)
		for territorio in (self.delegacion, otra):
			for nombre in ('Meta pendiente', 'Meta completada'):
				meta = ItemMeta.objects.create(
					periodo=nuevo, delegacion=territorio, nombre=nombre, meta=20, ponderacion=50,
				)
				meta.roles.add(self.rol)
		procesar_programaciones(hoy)
		self.assertFalse(instancia.programaciones.filter(delegacion=self.delegacion).exists())
		admin = User.objects.create_superuser('admin-reactivar', 'admin-reactivar@example.test')
		admin.security_profile.correo_verificado = True
		admin.security_profile.save(update_fields=['correo_verificado'])
		self.client.force_login(admin)
		self.assertEqual(self.client.post(reverse('activar_delegacion', args=[self.delegacion.pk])).status_code, 302)
		destino = instancia.programaciones.get(delegacion=self.delegacion)
		pendiente = self.funcionario.items.get(programacion=destino, nombre='Meta pendiente')
		completada = self.funcionario.items.get(programacion=destino, nombre='Meta completada')
		self.assertEqual((pendiente.avance, pendiente.meta), (3, 10))
		self.assertEqual(pendiente.item_meta.delegacion, self.delegacion)
		self.assertEqual((completada.avance, completada.meta), (0, 20))
		self.assertIsNone(completada.heredado_de_id)

	def test_topes_se_recalculan_y_el_cierre_conserva_todos_los_ajustes(self):
		from ficha_desempeno.views import _cumplimiento_ponderado

		periodo = self.crear_periodo('Período con topes', self.hoy, self.hoy + timedelta(days=10))
		programacion = self.crear_programacion(
			periodo, periodo.fecha_inicio, periodo.fecha_fin, estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)
		periodo.programacion = programacion
		for tipo, valor in (
			(Reconocimiento.TIPO_FELICITACION, 10),
			(Reconocimiento.TIPO_FELICITACION, 15),
			(Reconocimiento.TIPO_PENALIZACION, -5),
		):
			Reconocimiento.objects.create(
				funcionario=self.funcionario, periodo=periodo, programacion=programacion,
				tipo=tipo, valor=valor, motivo='Ajuste de prueba', fecha=self.hoy,
			)
		self.assertEqual(_cumplimiento_ponderado(self.funcionario, periodo), 20)
		periodo.limite_felicitaciones = 1
		periodo.limite_penalizaciones = 0
		periodo.save()
		self.assertEqual(_cumplimiento_ponderado(self.funcionario, periodo), 10)
		self.assertTrue(cerrar_programacion(programacion, fecha=self.hoy, user=self.usuario))
		snapshot = RendimientoPeriodoSnapshot.objects.get(programacion=programacion, funcionario=self.funcionario)
		self.assertEqual(snapshot.ajustes_total, Decimal('10'))
		self.assertEqual(list(snapshot.ajustes.values_list('afecta_puntaje', flat=True)), [True, False, False])

	def test_programaciones_de_una_delegacion_no_se_superponen(self):
		inicio = self.hoy + timedelta(days=1)
		primero = self.crear_periodo('Período uno', inicio, inicio + timedelta(days=9))
		segundo = self.crear_periodo('Período dos', inicio, inicio + timedelta(days=14))
		self.crear_programacion(primero, inicio, inicio + timedelta(days=9))
		conflicto = ProgramacionPeriodo(
			periodo=segundo,
			instancia=self.crear_instancia(segundo),
			delegacion=self.delegacion,
			fecha_inicio=inicio + timedelta(days=8),
			fecha_fin=inicio + timedelta(days=14),
		)
		with self.assertRaises(ValidationError):
			conflicto.full_clean()

	def test_periodo_vigente_usa_fechas_y_estado_de_su_programacion(self):
		periodo = self.crear_periodo(
			'Período activo', self.hoy - timedelta(days=2), self.hoy + timedelta(days=5),
		)
		programacion = self.crear_programacion(
			periodo,
			self.hoy - timedelta(days=2),
			self.hoy + timedelta(days=5),
			estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)
		vigente = periodo_vigente(delegacion=self.delegacion)
		self.assertEqual(vigente.pk, periodo.pk)
		self.assertEqual(vigente.programacion.pk, programacion.pk)
		self.assertEqual(periodo_en(self.hoy, delegacion=self.delegacion).pk, periodo.pk)
		self.assertEqual(vigente.estado, Periodo.ESTADO_ACTIVO)

	def test_periodo_base_sin_programacion_es_general(self):
		otra_delegacion = Delegacion.objects.create(
			nombre='Delegación para período base', encargado='Encargado',
			direccion='Calle 4', tipo=Delegacion.TIPO_URBANA,
		)
		periodo = self.crear_periodo(
			'Período base general', self.hoy - timedelta(days=2), self.hoy + timedelta(days=5),
			estado=Periodo.ESTADO_ACTIVO,
		)

		self.assertEqual(periodo_vigente(delegacion=self.delegacion).pk, periodo.pk)
		self.assertEqual(periodo_vigente(delegacion=otra_delegacion).pk, periodo.pk)

	def test_misma_definicion_tiene_programacion_independiente_por_delegacion(self):
		otra_delegacion = Delegacion.objects.create(
			nombre='Delegación independiente',
			encargado='Encargado',
			direccion='Calle 2',
			tipo=Delegacion.TIPO_URBANA,
		)
		inicio = self.hoy - timedelta(days=1)
		periodo = self.crear_periodo('Definición compartida', inicio, self.hoy + timedelta(days=5))
		periodo.delegaciones.add(otra_delegacion)
		self.crear_programacion(
			periodo, inicio, self.hoy + timedelta(days=5),
			estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)
		instancia_segunda = self.crear_instancia(periodo)
		ProgramacionPeriodo.objects.create(
			periodo=periodo,
			instancia=instancia_segunda,
			delegacion=otra_delegacion,
			fecha_inicio=self.hoy + timedelta(days=6),
			fecha_fin=self.hoy + timedelta(days=15),
		)

		self.assertEqual(periodo_vigente(delegacion=self.delegacion).pk, periodo.pk)
		self.assertIsNone(periodo_vigente(delegacion=otra_delegacion))

	def test_borrador_sin_items_no_inicia(self):
		periodo = self.crear_periodo('Borrador de medición', self.hoy, self.hoy + timedelta(days=9))
		programacion = self.crear_programacion(periodo, self.hoy, self.hoy + timedelta(days=9))
		self.assertEqual(procesar_programaciones(hoy=self.hoy)['borradores_bloqueados'], 1)
		programacion.refresh_from_db()
		self.assertEqual(programacion.estado, ProgramacionPeriodo.ESTADO_PROGRAMADO)

	def test_inicio_incluye_delegacion_creada_despues_de_programar(self):
		periodo = self.crear_periodo('Cobertura al inicio', self.hoy, self.hoy + timedelta(days=8))
		ItemMeta.objects.create(periodo=periodo, nombre='Meta operativa', meta=10, ponderacion=100).roles.add(self.rol)
		programacion = self.crear_programacion(periodo, self.hoy, self.hoy + timedelta(days=8))
		segunda = Delegacion.objects.create(nombre='Nueva delegación', direccion='Calle Dos')
		self.assertEqual(procesar_programaciones(hoy=self.hoy)['activadas'], 2)
		self.assertTrue(programacion.instancia.programaciones.filter(
			delegacion=segunda, estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		).exists())

	def test_programa_y_edita_items_con_metas_distintas_por_rol(self):
		admin = User.objects.create_superuser(username='admin_programacion_items', email='periodos@example.org', password='PruebasSeguras2026!')
		admin.security_profile.correo_verificado = True
		admin.security_profile.save(update_fields=['correo_verificado'])
		self.client.force_login(admin)
		otro_rol = rol.objects.create(nombre='Otro rol operativo')
		fin = self.hoy + timedelta(days=7)
		datos = {'nuevo_periodo_nombre': 'Medición conjunta', 'fecha_inicio': self.hoy.isoformat(),
		         'fecha_fin': fin.isoformat(), 'form-TOTAL_FORMS': 2, 'form-INITIAL_FORMS': 0}
		for indice, rol_item in enumerate([self.rol, otro_rol]):
			datos.update({f'form-{indice}-nombre': 'Informe mensual', f'form-{indice}-meta': 10 + indice,
			              f'form-{indice}-ponderacion': 100, f'form-{indice}-estado': 'on',
			              f'form-{indice}-roles': rol_item.pk})
		respuesta = self.client.post(reverse('programacion_global'), datos)
		self.assertEqual(respuesta.status_code, 302)
		periodo = Periodo.objects.get(nombre='Medición conjunta')
		self.assertEqual(set(periodo.items.values_list('roles__pk', 'meta')),
		                 {(self.rol.pk, Decimal(10)), (otro_rol.pk, Decimal(11))})
		instancia = periodo.instancias_programacion.get()
		self.assertEqual(instancia.programaciones.get().estado, ProgramacionPeriodo.ESTADO_ACTIVO)
		self.assertEqual(procesar_programaciones(hoy=self.hoy)['activadas'], 0)
		editar = reverse('editar_programacion', args=[instancia.pk])
		respuesta = self.client.get(editar)
		self.assertContains(respuesta, 'Término programado')
		datos.update({'nombre': periodo.nombre, 'fecha_fin': (fin + timedelta(days=3)).isoformat(),
		              'umbral_minimo_cumplimiento': 85, 'maximo_computable': 150,
		              'semaforo_verde': 85, 'semaforo_ambar': 65, 'form-INITIAL_FORMS': 2})
		for indice, item in enumerate(periodo.items.order_by('pk')):
			datos[f'form-{indice}-id'] = item.pk
		respuesta = self.client.post(editar, datos)
		self.assertEqual(respuesta.status_code, 302)
		periodo.refresh_from_db()
		self.assertEqual(periodo.umbral_minimo_cumplimiento, Decimal(85))
		self.assertEqual(instancia.programaciones.get().fecha_fin, fin + timedelta(days=3))

	def test_edicion_modal_muestra_confirmacion_de_borrador_y_preserva_item_inhabilitado(self):
		admin = User.objects.create_superuser('modal-programa', 'modal-programa@example.org')
		admin.security_profile.correo_verificado = True
		admin.security_profile.save(update_fields=['correo_verificado'])
		self.client.force_login(admin)
		inicio = self.hoy + timedelta(days=5)
		periodo = self.crear_periodo('Programación modal', inicio, inicio + timedelta(days=10))
		programacion = self.crear_programacion(periodo, periodo.fecha_inicio, periodo.fecha_fin)
		escondida = Delegacion.objects.create(nombre='Delegación inhabilitada', direccion='Calle Dos', activo=False)
		item = ItemMeta.objects.create(periodo=periodo, delegacion=escondida, nombre='Meta territorial', meta=10, ponderacion=100)
		item.roles.add(self.rol)
		url = reverse('editar_programacion', args=[programacion.instancia_id])
		headers = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
		modal = self.client.get(url, **headers)
		self.assertContains(modal, 'data-periodo-edit-form')
		for respuesta in (modal, self.client.get(reverse('programacion_global'))):
			self.assertContains(respuesta, 'data-arrastrar-item draggable="true"')
			self.assertContains(respuesta, f'data-color-delegacion="{self.delegacion.color}"')
			self.assertContains(respuesta, 'sgr-pista-carriles')
		datos = {
			'nombre': periodo.nombre, 'fecha_inicio': periodo.fecha_inicio, 'fecha_fin': periodo.fecha_fin,
			'maximo_computable': 150, 'umbral_minimo_cumplimiento': 80, 'semaforo_verde': 80, 'semaforo_ambar': 60,
			'form-TOTAL_FORMS': 1, 'form-INITIAL_FORMS': 0, 'form-0-nombre': 'Meta para corregir',
			'form-0-roles': self.rol.pk, 'form-0-meta': 10, 'form-0-ponderacion': 80, 'form-0-estado': 'on',
		}
		respuesta = self.client.post(url, datos, **headers)
		self.assertContains(respuesta, 'data-confirmacion-borrador', status_code=400)
		self.assertEqual(self.client.post(url, {**datos, 'guardar_borrador': '1'}, **headers).status_code, 200)
		item.refresh_from_db()
		self.assertTrue(item.estado)

	def test_borrador_exige_confirmacion_y_fecha_vigente_antes_de_iniciar(self):
		admin = User.objects.create_superuser(username='admin_borradores', email='borradores@example.org')
		admin.security_profile.correo_verificado = True
		admin.security_profile.save(update_fields=['correo_verificado'])
		self.client.force_login(admin)
		otra = Delegacion.objects.create(nombre='Otra delegación', direccion='Calle Dos')
		url = reverse('programacion_global')
		datos = {
			'nuevo_periodo_nombre': 'Borrador de evaluación', 'fecha_inicio': self.hoy.isoformat(),
			'fecha_fin': (self.hoy + timedelta(days=7)).isoformat(),
			'form-TOTAL_FORMS': 1, 'form-INITIAL_FORMS': 0, 'form-0-nombre': 'Informe mensual',
			'form-0-meta': 10, 'form-0-ponderacion': '80.25', 'form-0-roles': self.rol.pk, 'form-0-estado': 'on',
		}
		respuesta = self.client.post(url, datos)
		self.assertContains(respuesta, 'Guardar como borrador')
		self.assertContains(respuesta, '80.25%')
		self.assertFalse(Periodo.objects.filter(nombre=datos['nuevo_periodo_nombre']).exists())
		ayer = (self.hoy - timedelta(days=1)).isoformat()
		respuesta = self.client.post(url, {**datos, 'fecha_inicio': ayer, 'guardar_borrador': '1'})
		self.assertContains(respuesta, 'El inicio debe ser hoy o una fecha futura.')
		self.assertNotContains(respuesta, 'data-confirmacion-borrador')
		self.assertFalse(Periodo.objects.filter(nombre=datos['nuevo_periodo_nombre']).exists())

		respuesta = self.client.post(url, {**datos, 'form-0-ponderacion': '101', 'guardar_borrador': '1'})
		self.assertNotContains(respuesta, 'data-confirmacion-borrador')
		self.assertFalse(Periodo.objects.filter(nombre=datos['nuevo_periodo_nombre']).exists())

		self.assertRedirects(self.client.post(url, {**datos, 'guardar_borrador': '1'}), url)
		periodo = Periodo.objects.get(nombre=datos['nuevo_periodo_nombre'])
		instancia = periodo.instancias_programacion.get()
		self.assertEqual(instancia.programaciones.filter(estado=ProgramacionPeriodo.ESTADO_PROGRAMADO).count(), 2)
		self.assertEqual(procesar_programaciones(hoy=self.hoy)['activadas'], 0)
		editar = reverse('editar_programacion', args=[instancia.pk])
		datos.update({
			'nombre': periodo.nombre, 'umbral_minimo_cumplimiento': 80, 'maximo_computable': 150,
			'semaforo_verde': 80, 'semaforo_ambar': 60, 'form-INITIAL_FORMS': 1,
			'form-0-id': periodo.items.get().pk, 'form-0-ponderacion': 100,
		})
		respuesta = self.client.post(editar, {**datos, 'fecha_inicio': ayer})
		self.assertContains(respuesta, 'El inicio debe ser hoy o una fecha futura.')
		self.assertEqual(periodo.items.get().ponderacion, Decimal('80.25'))
		self.assertRedirects(self.client.post(editar, datos), url)
		self.assertEqual(set(instancia.programaciones.filter(estado=ProgramacionPeriodo.ESTADO_ACTIVO)
		                     .values_list('delegacion_id', flat=True)), {self.delegacion.pk, otra.pk})

	def test_procesamiento_activa_programacion_al_llegar_su_fecha(self):
		periodo = self.crear_periodo(
			'Período automático', self.hoy, self.hoy + timedelta(days=9),
		)
		programacion = self.crear_programacion(
			periodo, self.hoy, self.hoy + timedelta(days=9),
		)

		ItemMeta.objects.create(periodo=periodo, nombre='Meta operativa', meta=10, ponderacion=100).roles.add(self.rol)

		resultado = procesar_programaciones(hoy=self.hoy)

		programacion.refresh_from_db()
		self.assertEqual(resultado, {'activadas': 1, 'cerradas': 0, 'conflictos': 0})
		self.assertEqual(programacion.estado, ProgramacionPeriodo.ESTADO_ACTIVO)
		self.assertEqual(programacion.inicio_real, self.hoy)
		self.assertEqual(procesar_programaciones(hoy=self.hoy)['activadas'], 0)

	def test_programacion_sin_metas_pendientes_no_usa_avance_legacy(self):
		from ficha_desempeno.views import _cumplimiento_ponderado

		periodo = self.crear_periodo(
			'Período sin metas pendientes', self.hoy, self.hoy + timedelta(days=9),
		)
		self.crear_programacion(
			periodo, self.hoy, self.hoy + timedelta(days=9),
			estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)
		self.funcionario.avance_actual = 8
		self.funcionario.save(update_fields=['avance_actual'])

		self.assertEqual(_cumplimiento_ponderado(self.funcionario), 0.0)

	def test_planificador_general_renderiza_y_crea_programacion(self):
		admin = User.objects.create_superuser(
			username='admin_programacion',
			email='admin_programacion@example.org',
			password='Municipal@2026Segura',
		)
		admin.security_profile.correo_verificado = True
		admin.security_profile.save(update_fields=['correo_verificado'])
		self.client.force_login(admin)
		inicio = self.hoy + timedelta(days=2)
		url = reverse('programacion_global')
		respuesta = self.client.get(url)
		self.assertEqual(respuesta.status_code, 200)
		self.assertContains(respuesta, 'Programación general')
		self.assertContains(respuesta, 'periodo-trimestral')

		respuesta = self.client.post(url, {
			'nuevo_periodo_nombre': 'Período para programar', 'guardar_borrador': '1',
			'fecha_inicio': inicio.isoformat(),
			'fecha_fin': (inicio + timedelta(days=89)).isoformat(),
		})
		self.assertEqual(respuesta.status_code, 302)
		periodo = Periodo.objects.get(nombre='Período para programar')
		self.assertFalse(periodo.items.exists())
		self.assertNotContains(self.client.get(url), 'Usar un período existente')
		self.assertNotContains(self.client.get(url), 'Copiar ítems')
		self.assertTrue(ProgramacionPeriodo.objects.filter(
			periodo=periodo,
			delegacion=self.delegacion,
		).exists())
		self.assertRedirects(
			self.client.get(reverse('programacion_lista')),
			reverse('programacion_global'),
		)

	def test_lista_global_incluye_estados_y_usa_orden_cronologico(self):
		admin = User.objects.create_superuser(
			username='admin_lista_cronologica',
			email='admin_lista_cronologica@example.org',
			password='Municipal@2026Segura',
		)
		admin.security_profile.correo_verificado = True
		admin.security_profile.save(update_fields=['correo_verificado'])
		self.client.force_login(admin)

		cerrado = self.crear_periodo(
			'Histórico cerrado', self.hoy - timedelta(days=30), self.hoy - timedelta(days=20),
		)
		self.crear_programacion(
			cerrado, self.hoy - timedelta(days=30), self.hoy - timedelta(days=20),
			estado=ProgramacionPeriodo.ESTADO_CERRADO,
		)
		actual = self.crear_periodo(
			'Período actual', self.hoy - timedelta(days=10), self.hoy + timedelta(days=5),
		)
		self.crear_programacion(
			actual, self.hoy - timedelta(days=10), self.hoy + timedelta(days=5),
			estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)
		cancelado = self.crear_periodo(
			'Período cancelado', self.hoy + timedelta(days=8), self.hoy + timedelta(days=17),
		)
		self.crear_programacion(
			cancelado, self.hoy + timedelta(days=8), self.hoy + timedelta(days=17),
			estado=ProgramacionPeriodo.ESTADO_CANCELADO,
		)
		futuro = self.crear_periodo(
			'Próximo período', self.hoy + timedelta(days=18), self.hoy + timedelta(days=27),
		)
		self.crear_programacion(
			futuro, self.hoy + timedelta(days=18), self.hoy + timedelta(days=27),
		)

		respuesta = self.client.get(reverse('programacion_global'))

		self.assertEqual(respuesta.status_code, 200)
		self.assertEqual(
			[fila['periodo'].pk for fila in respuesta.context['programaciones_timeline']],
			[cerrado.pk, actual.pk, cancelado.pk, futuro.pk],
		)
		fila_futura = respuesta.context['programaciones_timeline'][-1]
		self.assertEqual(fila_futura['estado'], ProgramacionPeriodo.ESTADO_PROGRAMADO)
		self.assertContains(respuesta, 'Editar programación')
		self.assertContains(respuesta, 'Borrador')

	def test_lista_global_agrupa_programaciones_iguales_y_advierte_diferencias(self):
		admin = User.objects.create_superuser(
			username='admin_lista_agrupada',
			email='admin_lista_agrupada@example.org',
			password='Municipal@2026Segura',
		)
		admin.security_profile.correo_verificado = True
		admin.security_profile.save(update_fields=['correo_verificado'])
		self.client.force_login(admin)
		segunda = Delegacion.objects.create(
			nombre='Segunda delegación de timeline', encargado='Encargado',
			direccion='Calle 5', tipo=Delegacion.TIPO_URBANA,
		)
		inicio = self.hoy + timedelta(days=5)
		periodo = self.crear_periodo('Período común agrupado', inicio, inicio + timedelta(days=20))
		periodo.delegaciones.add(segunda)
		instancia = self.crear_instancia(periodo)
		self.crear_programacion(periodo, inicio, inicio + timedelta(days=20), instancia=instancia)
		ProgramacionPeriodo.objects.create(
			periodo=periodo,
			instancia=instancia,
			delegacion=segunda,
			fecha_inicio=inicio,
			fecha_fin=inicio + timedelta(days=20),
		)
		periodo_incompleto = self.crear_periodo(
			'Período con cobertura incompleta', inicio + timedelta(days=30), inicio + timedelta(days=40),
		)
		self.crear_programacion(
			periodo_incompleto,
			inicio + timedelta(days=30),
			inicio + timedelta(days=40),
		)

		respuesta = self.client.get(reverse('programacion_global'))
		coincidentes = [
			fila for fila in respuesta.context['programaciones_timeline']
			if fila['periodo'].pk == periodo.pk
		]
		self.assertEqual(len(coincidentes), 1)
		self.assertEqual(coincidentes[0]['cantidad_delegaciones'], 2)
		self.assertFalse(coincidentes[0]['inconsistente'])
		incompleto = next(
			fila for fila in respuesta.context['programaciones_timeline']
			if fila['periodo'].pk == periodo_incompleto.pk
		)
		self.assertEqual(incompleto['cantidad_delegaciones'], 1)
		self.assertEqual(incompleto['total_delegaciones'], 2)
		self.assertTrue(incompleto['inconsistente'])

		ProgramacionPeriodo.objects.filter(periodo=periodo, delegacion=segunda).update(
			fecha_fin=inicio + timedelta(days=25),
		)
		respuesta = self.client.get(reverse('programacion_global'))
		variantes = [
			fila for fila in respuesta.context['programaciones_timeline']
			if fila['periodo'].pk == periodo.pk
		]
		self.assertEqual(len(variantes), 2)
		self.assertTrue(all(fila['inconsistente'] for fila in variantes))
		self.assertContains(respuesta, 'Se muestran sus variantes')

	def test_programacion_general_aplica_a_las_delegaciones_habilitadas(self):
		admin = User.objects.create_superuser(
			username='admin_programacion_global',
			email='admin_programacion_global@example.org',
			password='Municipal@2026Segura',
		)
		admin.security_profile.correo_verificado = True
		admin.security_profile.save(update_fields=['correo_verificado'])
		self.client.force_login(admin)
		segunda = Delegacion.objects.create(
			nombre='Delegación general', encargado='Encargado',
			direccion='Calle 2', tipo=Delegacion.TIPO_URBANA,
			activo=False,
		)
		inicio = self.hoy + timedelta(days=3)
		url = reverse('programacion_global')
		for desplazamiento, nombre, umbral, meta in (
			(0, 'Primera medición general', 92, 10),
			(90, 'Segunda medición general', 83, 20),
		):
			fecha = inicio + timedelta(days=desplazamiento)
			respuesta = self.client.post(url, {
				'nuevo_periodo_nombre': nombre,
				'fecha_inicio': fecha.isoformat(),
				'fecha_fin': (fecha + timedelta(days=89)).isoformat(),
				'umbral_minimo_cumplimiento': umbral,
				'form-TOTAL_FORMS': 1, 'form-INITIAL_FORMS': 0,
				'form-0-nombre': 'Meta general', 'form-0-meta': meta, 'form-0-ponderacion': 100,
				'form-0-estado': 'on', 'form-0-roles': self.rol.pk,
			})
			self.assertRedirects(respuesta, url, fetch_redirect_response=False)
			periodo = Periodo.objects.get(nombre=nombre)
			self.assertEqual(periodo.umbral_minimo_cumplimiento, umbral)
			self.assertEqual(periodo.items.get().meta, meta)
			instancia = periodo.instancias_programacion.get()
			self.assertEqual(set(instancia.programaciones.values_list('delegacion_id', flat=True)),
			                 {self.delegacion.pk})
			self.assertEqual(self.client.get(reverse('editar_programacion', args=[instancia.pk])).status_code, 200)

		primera = Periodo.objects.get(nombre='Primera medición general')
		edit = self.client.post(reverse('editar_programacion', args=[primera.instancias_programacion.get().pk]), {
			'nombre': primera.nombre, 'fecha_inicio': primera.fecha_inicio, 'fecha_fin': primera.fecha_fin,
			'umbral_minimo_cumplimiento': 95, 'maximo_computable': 150,
			'semaforo_verde': 80, 'semaforo_ambar': 60,
			'form-TOTAL_FORMS': 1, 'form-INITIAL_FORMS': 1, 'form-0-id': primera.items.get().pk,
			'form-0-nombre': 'Meta general', 'form-0-meta': 12, 'form-0-ponderacion': 100,
			'form-0-estado': 'on', 'form-0-roles': self.rol.pk,
		})
		self.assertRedirects(edit, url, fetch_redirect_response=False)
		primera.refresh_from_db()
		self.assertEqual(primera.umbral_minimo_cumplimiento, 95)
		self.assertEqual(primera.items.get().meta, 12)
		otra = Periodo.objects.get(nombre='Segunda medición general')
		self.assertEqual(otra.umbral_minimo_cumplimiento, 83)
		self.assertEqual(otra.items.get().meta, 20)
		self.assertContains(self.client.get(url), 'incluidas las inactivas')

	def test_programacion_general_no_aplica_parcialmente_ante_conflicto(self):
		admin = User.objects.create_superuser(
			username='admin_programacion_conflicto',
			email='admin_programacion_conflicto@example.org',
			password='Municipal@2026Segura',
		)
		admin.security_profile.correo_verificado = True
		admin.security_profile.save(update_fields=['correo_verificado'])
		self.client.force_login(admin)
		segunda = Delegacion.objects.create(
			nombre='Delegación sin conflicto', encargado='Encargado',
			direccion='Calle 3', tipo=Delegacion.TIPO_URBANA,
		)
		inicio = self.hoy + timedelta(days=10)
		conflicto = self.crear_periodo(
			'Período que genera conflicto', inicio, inicio + timedelta(days=20),
		)
		self.crear_programacion(conflicto, inicio, inicio + timedelta(days=20))
		respuesta = self.client.post(reverse('programacion_global'), {
			'nuevo_periodo_nombre': 'Nuevo período general',
			'form-TOTAL_FORMS': 1, 'form-INITIAL_FORMS': 0,
			'form-0-nombre': 'Meta nueva', 'form-0-meta': 10, 'form-0-ponderacion': 100,
			'form-0-estado': 'on', 'form-0-roles': self.rol.pk,
			'fecha_inicio': (inicio + timedelta(days=5)).isoformat(),
			'fecha_fin': (inicio + timedelta(days=30)).isoformat(),
		})

		self.assertEqual(respuesta.status_code, 200)
		self.assertContains(
			respuesta,
			'No es posible programar el período porque sus fechas se superponen '
			'con otro período. No se aplicaron cambios.',
		)
		self.assertEqual(
			list(respuesta.context['form'].non_field_errors()),
			[
				'No es posible programar el período porque sus fechas se superponen '
				'con otro período. No se aplicaron cambios.',
			],
		)
		self.assertContains(respuesta, 'id="sgr-form-errors"')
		self.assertFalse(Periodo.objects.filter(nombre='Nuevo período general').exists())
		self.assertFalse(ProgramacionPeriodo.objects.filter(delegacion=segunda).exists())
		self.assertFalse(ItemMeta.objects.filter(nombre='Meta nueva').exists())
		self.assertContains(respuesta, 'Meta nueva')

	def test_programacion_general_preserva_cancelada_y_crea_instancia_nueva(self):
		admin = User.objects.create_superuser(
			username='admin_programacion_reutilizar',
			email='admin_programacion_reutilizar@example.org',
			password='Municipal@2026Segura',
		)
		admin.security_profile.correo_verificado = True
		admin.security_profile.save(update_fields=['correo_verificado'])
		self.client.force_login(admin)
		inicio = self.hoy + timedelta(days=15)
		periodo = self.crear_periodo('Período cancelado reutilizable', inicio, inicio + timedelta(days=89))
		ItemMeta.objects.create(
			periodo=periodo, nombre='Meta reutilizable', meta=10, ponderacion=100,
		)
		cancelada = self.crear_programacion(
			periodo, inicio - timedelta(days=90), inicio - timedelta(days=1),
			estado=ProgramacionPeriodo.ESTADO_CANCELADO,
		)
		url = reverse('programacion_global')
		base = {
			'nuevo_periodo_nombre': 'Período futuro independiente', 'guardar_borrador': '1',
			'fecha_inicio': inicio.isoformat(),
			'fecha_fin': (inicio + timedelta(days=89)).isoformat(),
		}
		for campo in ('periodo', 'clonar_items_de'):
			respuesta = self.client.post(url, {**base, campo: periodo.pk})
			self.assertContains(respuesta, 'Ya no se pueden reutilizar ni copiar períodos.')
			self.assertFalse(Periodo.objects.filter(nombre=base['nuevo_periodo_nombre']).exists())

		self.assertRedirects(self.client.post(url, base), url, fetch_redirect_response=False)
		cancelada.refresh_from_db()
		self.assertEqual(cancelada.estado, ProgramacionPeriodo.ESTADO_CANCELADO)
		self.assertEqual(cancelada.fecha_inicio, inicio - timedelta(days=90))
		self.assertEqual(periodo.instancias_programacion.count(), 1)
		nuevo = Periodo.objects.get(nombre=base['nuevo_periodo_nombre'])
		self.assertEqual(nuevo.instancias_programacion.get().numero, 1)
		self.assertFalse(nuevo.items.exists())


	def test_programacion_cancelada_no_se_activa_automaticamente(self):
		periodo = self.crear_periodo('Período cancelado', self.hoy, self.hoy + timedelta(days=9))
		programacion = self.crear_programacion(
			periodo, self.hoy, self.hoy + timedelta(days=9),
			estado=ProgramacionPeriodo.ESTADO_CANCELADO,
		)

		resultado = procesar_programaciones(hoy=self.hoy)

		programacion.refresh_from_db()
		self.assertEqual(resultado, {'activadas': 0, 'cerradas': 0, 'conflictos': 0})
		self.assertEqual(programacion.estado, ProgramacionPeriodo.ESTADO_CANCELADO)

	def test_procesamiento_global_no_avanza_delegaciones_si_una_tiene_conflicto(self):
		segunda = Delegacion.objects.create(
			nombre='Delegación con conflicto global', encargado='Encargado',
			direccion='Calle 6', tipo=Delegacion.TIPO_URBANA,
		)
		inicio = self.hoy
		periodo_global = self.crear_periodo(
			'Período de inicio global', inicio, inicio + timedelta(days=10),
		)
		periodo_global.delegaciones.add(segunda)
		instancia_global = self.crear_instancia(periodo_global)
		programacion_primera = self.crear_programacion(
			periodo_global, inicio, inicio + timedelta(days=10), instancia=instancia_global,
		)
		programacion_segunda = ProgramacionPeriodo.objects.create(
			periodo=periodo_global,
			instancia=instancia_global,
			delegacion=segunda,
			fecha_inicio=inicio,
			fecha_fin=inicio + timedelta(days=10),
		)
		periodo_en_conflicto = self.crear_periodo(
			'Período que colisiona', inicio + timedelta(days=5), inicio + timedelta(days=15),
		)
		periodo_en_conflicto.delegaciones.add(segunda)
		ProgramacionPeriodo.objects.create(
			periodo=periodo_en_conflicto,
			instancia=self.crear_instancia(periodo_en_conflicto),
			delegacion=segunda,
			fecha_inicio=inicio + timedelta(days=5),
			fecha_fin=inicio + timedelta(days=15),
		)

		resultado = procesar_programaciones(hoy=self.hoy)

		self.assertEqual(resultado, {'activadas': 0, 'cerradas': 0, 'conflictos': 1})
		programacion_primera.refresh_from_db()
		programacion_segunda.refresh_from_db()
		self.assertEqual(programacion_primera.estado, ProgramacionPeriodo.ESTADO_PROGRAMADO)
		self.assertEqual(programacion_segunda.estado, ProgramacionPeriodo.ESTADO_PROGRAMADO)

	def test_comando_procesador_reporta_conflictos_como_error(self):
		primera = self.crear_periodo(
			'Período para comando con conflicto',
			self.hoy,
			self.hoy + timedelta(days=10),
		)
		self.crear_programacion(primera, self.hoy, self.hoy + timedelta(days=10))
		segunda = self.crear_periodo(
			'Período que colisiona con comando',
			self.hoy + timedelta(days=5),
			self.hoy + timedelta(days=15),
		)
		self.crear_programacion(
			segunda,
			self.hoy + timedelta(days=5),
			self.hoy + timedelta(days=15),
		)

		with self.assertRaisesRegex(CommandError, 'conflictos en 1 delegación'):
			call_command('procesar_periodos_programados', fecha=self.hoy.isoformat())

	def test_comando_repara_instancia_global_con_vista_previa_e_idempotencia(self):
		fecha_inicio = self.hoy - timedelta(days=4)
		fecha_fin = fecha_inicio + timedelta(days=90)
		periodo = self.crear_periodo('Período para reparar', fecha_inicio, fecha_fin)
		periodo_base = Periodo.objects.create(
			nombre='Período base legacy',
			fecha_inicio=fecha_inicio - timedelta(days=7),
			fecha_fin=fecha_fin,
			estado=Periodo.ESTADO_ACTIVO,
		)
		delegaciones = [self.delegacion]
		for indice in range(2, 16):
			delegaciones.append(Delegacion.objects.create(
				nombre=f'Delegación de reparación {indice}',
				encargado='Encargado',
				direccion=f'Calle {indice}',
				tipo=Delegacion.TIPO_URBANA,
			))
		periodo.delegaciones.set(delegaciones)

		instancia = self.crear_instancia(periodo)
		primera_instancia = []
		for delegacion in delegaciones:
			primera_instancia.append(ProgramacionPeriodo.objects.create(
				periodo=periodo,
				instancia=instancia,
				delegacion=delegacion,
				fecha_inicio=fecha_inicio,
				fecha_fin=fecha_fin,
			))

		instancia_futura = InstanciaProgramacion.objects.create(periodo=periodo, numero=2)
		futuras = []
		for delegacion in delegaciones:
			futuras.append(ProgramacionPeriodo.objects.create(
				periodo=periodo,
				instancia=instancia_futura,
				delegacion=delegacion,
				fecha_inicio=fecha_fin + timedelta(days=1),
				fecha_fin=fecha_fin + timedelta(days=91),
			))

		ItemMeta.objects.create(periodo=periodo, nombre='Meta operativa', meta=10, ponderacion=100).roles.add(self.rol)

		vista_previa = StringIO()
		call_command(
			'reparar_programacion_periodo',
			'--periodo-id', str(periodo.pk),
			'--instancia', '1',
			'--delegaciones-esperadas', '15',
			stdout=vista_previa,
		)
		self.assertIn('Vista previa', vista_previa.getvalue())
		self.assertTrue(all(
			programacion.estado == ProgramacionPeriodo.ESTADO_PROGRAMADO
			for programacion in primera_instancia
		))

		salida = StringIO()
		call_command(
			'reparar_programacion_periodo',
			'--periodo-id', str(periodo.pk),
			'--instancia', '1',
			'--delegaciones-esperadas', '15',
			'--apply',
			stdout=salida,
		)
		self.assertIn('Se activaron 15 programaciones', salida.getvalue())
		for programacion in primera_instancia + futuras:
			programacion.refresh_from_db()
		self.assertTrue(all(
			programacion.estado == ProgramacionPeriodo.ESTADO_ACTIVO
			and programacion.inicio_real == fecha_inicio
			for programacion in primera_instancia
		))
		self.assertTrue(all(
			programacion.estado == ProgramacionPeriodo.ESTADO_PROGRAMADO
			for programacion in futuras
		))
		periodo_base.refresh_from_db()
		self.assertEqual(periodo_base.estado, Periodo.ESTADO_ACTIVO)
		self.assertEqual(
			periodo_vigente(delegacion=self.delegacion).pk,
			periodo.pk,
		)

		repeticion = StringIO()
		call_command(
			'reparar_programacion_periodo',
			'--periodo-id', str(periodo.pk),
			'--instancia', '1',
			'--delegaciones-esperadas', '15',
			'--apply',
			stdout=repeticion,
		)
		self.assertIn('ya estaba activa', repeticion.getvalue())

	def test_comando_reparacion_bloquea_cobertura_incompleta(self):
		fecha_inicio = self.hoy - timedelta(days=1)
		periodo = self.crear_periodo(
			'Período de reparación incompleto',
			fecha_inicio,
			self.hoy + timedelta(days=10),
		)
		programacion = self.crear_programacion(
			periodo,
			fecha_inicio,
			self.hoy + timedelta(days=10),
		)

		with self.assertRaisesRegex(CommandError, 'se encontraron 1'):
			call_command(
				'reparar_programacion_periodo',
				'--periodo-id', str(periodo.pk),
				'--instancia', '1',
				'--delegaciones-esperadas', '15',
				'--apply',
			)

		programacion.refresh_from_db()
		self.assertEqual(programacion.estado, ProgramacionPeriodo.ESTADO_PROGRAMADO)

	def test_comando_reparacion_revierte_todo_si_una_delegacion_falla(self):
		fecha_inicio = self.hoy - timedelta(days=1)
		fecha_fin = self.hoy + timedelta(days=10)
		periodo = self.crear_periodo(
			'Período de reparación con rollback',
			fecha_inicio,
			fecha_fin,
		)
		otra_delegacion = Delegacion.objects.create(
			nombre='Segunda delegación para rollback',
			encargado='Encargado',
			direccion='Calle 16',
			tipo=Delegacion.TIPO_URBANA,
		)
		periodo.delegaciones.add(otra_delegacion)
		instancia = self.crear_instancia(periodo)
		programaciones = [
			self.crear_programacion(
				periodo, fecha_inicio, fecha_fin, instancia=instancia,
			),
			ProgramacionPeriodo.objects.create(
				periodo=periodo,
				instancia=instancia,
				delegacion=otra_delegacion,
				fecha_inicio=fecha_inicio,
				fecha_fin=fecha_fin,
			),
		]
		llamadas = 0

		def iniciar_y_fallar_en_segunda(programacion, **kwargs):
			nonlocal llamadas
			llamadas += 1
			if llamadas == 2:
				raise ValidationError('Fallo simulado.')
			return iniciar_programacion(programacion, **kwargs)

		with patch(
			'gestorPeriodosApp.management.commands.reparar_programacion_periodo.'
			'iniciar_programacion',
			side_effect=iniciar_y_fallar_en_segunda,
		):
			with self.assertRaisesRegex(CommandError, 'no se aplicaron cambios'):
				salida = StringIO()
				call_command(
					'reparar_programacion_periodo',
					'--periodo-id', str(periodo.pk),
					'--instancia', '1',
					'--delegaciones-esperadas', '2',
					'--apply',
					stdout=salida,
				)

		for programacion in programaciones:
			programacion.refresh_from_db()
			self.assertEqual(programacion.estado, ProgramacionPeriodo.ESTADO_PROGRAMADO)

	def test_procesamiento_global_activa_todas_las_delegaciones_juntas(self):
		segunda = Delegacion.objects.create(
			nombre='Segunda delegación para inicio global', encargado='Encargado',
			direccion='Calle 7', tipo=Delegacion.TIPO_URBANA,
		)
		periodo = self.crear_periodo(
			'Período sincronizado', self.hoy, self.hoy + timedelta(days=10),
		)
		periodo.delegaciones.add(segunda)
		instancia = self.crear_instancia(periodo)
		primera = self.crear_programacion(
			periodo, self.hoy, self.hoy + timedelta(days=10), instancia=instancia,
		)
		otra = ProgramacionPeriodo.objects.create(
			periodo=periodo,
			instancia=instancia,
			delegacion=segunda,
			fecha_inicio=self.hoy,
			fecha_fin=self.hoy + timedelta(days=10),
		)

		ItemMeta.objects.create(periodo=periodo, nombre='Meta operativa', meta=10, ponderacion=100).roles.add(self.rol)

		resultado = procesar_programaciones(hoy=self.hoy)

		self.assertEqual(resultado, {'activadas': 2, 'cerradas': 0, 'conflictos': 0})
		primera.refresh_from_db()
		otra.refresh_from_db()
		self.assertEqual(primera.estado, ProgramacionPeriodo.ESTADO_ACTIVO)
		self.assertEqual(otra.estado, ProgramacionPeriodo.ESTADO_ACTIVO)

	def test_comando_de_transicion_previsualiza_y_aplica_sin_modificar_periodos_base(self):
		activo = self.crear_periodo('Período específico activo', self.hoy - timedelta(days=2), self.hoy + timedelta(days=5))
		programacion_activa = self.crear_programacion(
			activo, self.hoy - timedelta(days=2), self.hoy + timedelta(days=5),
			estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)
		programado = self.crear_periodo('Período específico futuro', self.hoy, self.hoy + timedelta(days=10))
		programacion_futura = self.crear_programacion(
			programado, self.hoy, self.hoy + timedelta(days=10),
		)
		periodo_base = Periodo.objects.create(nombre='Período base sin programación', estado=Periodo.ESTADO_ACTIVO)

		vista_previa = StringIO()
		call_command('finalizar_periodos_especificos', stdout=vista_previa)
		self.assertIn('Vista previa', vista_previa.getvalue())
		programacion_activa.refresh_from_db()
		programacion_futura.refresh_from_db()
		self.assertEqual(programacion_activa.estado, ProgramacionPeriodo.ESTADO_ACTIVO)
		self.assertEqual(programacion_futura.estado, ProgramacionPeriodo.ESTADO_PROGRAMADO)

		salida = StringIO()
		call_command('finalizar_periodos_especificos', '--apply', stdout=salida)
		programacion_activa.refresh_from_db()
		programacion_futura.refresh_from_db()
		periodo_base.refresh_from_db()
		self.assertEqual(programacion_activa.estado, ProgramacionPeriodo.ESTADO_CERRADO)
		self.assertEqual(programacion_activa.cierre_real, self.hoy)
		self.assertEqual(programacion_futura.estado, ProgramacionPeriodo.ESTADO_CANCELADO)
		self.assertEqual(periodo_base.estado, Periodo.ESTADO_ACTIVO)
		self.assertIn('1 programaciones cerradas y 1 canceladas', salida.getvalue())

	def test_comando_limpieza_elimina_programaciones_desde_hoy_y_preserva_periodos(self):
		periodo_vigente = self.crear_periodo(
			'Período de prueba vigente', self.hoy - timedelta(days=2), self.hoy + timedelta(days=5),
		)
		programacion_vigente = self.crear_programacion(
			periodo_vigente, self.hoy - timedelta(days=2), self.hoy + timedelta(days=5),
			estado=ProgramacionPeriodo.ESTADO_CERRADO,
		)
		periodo_futuro = self.crear_periodo(
			'Período de prueba futuro', self.hoy, self.hoy + timedelta(days=10),
		)
		programacion_futura = self.crear_programacion(
			periodo_futuro, self.hoy, self.hoy + timedelta(days=10),
			estado=ProgramacionPeriodo.ESTADO_CANCELADO,
		)
		periodo_antiguo = self.crear_periodo(
			'Período histórico', self.hoy - timedelta(days=10), self.hoy - timedelta(days=1),
		)
		programacion_antigua = self.crear_programacion(
			periodo_antiguo, self.hoy - timedelta(days=10), self.hoy - timedelta(days=1),
			estado=ProgramacionPeriodo.ESTADO_CERRADO,
		)
		instancias_eliminables = [
			programacion_vigente.instancia_id,
			programacion_futura.instancia_id,
		]

		vista_previa = StringIO()
		call_command('limpiar_programaciones_prueba', stdout=vista_previa)
		self.assertIn(f'{self.hoy}: 2.', vista_previa.getvalue())
		self.assertEqual(
			ProgramacionPeriodo.objects.filter(
				pk__in=[programacion_vigente.pk, programacion_futura.pk, programacion_antigua.pk],
			).count(),
			3,
		)

		salida = StringIO()
		call_command('limpiar_programaciones_prueba', '--apply', stdout=salida)
		self.assertFalse(ProgramacionPeriodo.objects.filter(
			pk__in=[programacion_vigente.pk, programacion_futura.pk],
		).exists())
		self.assertFalse(InstanciaProgramacion.objects.filter(
			pk__in=instancias_eliminables,
		).exists())
		self.assertTrue(InstanciaProgramacion.objects.filter(
			pk=programacion_antigua.instancia_id,
		).exists())
		self.assertTrue(ProgramacionPeriodo.objects.filter(pk=programacion_antigua.pk).exists())
		self.assertEqual(
			Periodo.objects.filter(
				pk__in=[periodo_vigente.pk, periodo_futuro.pk, periodo_antiguo.pk],
			).count(),
			3,
		)
		self.assertEqual(periodo_vigente.delegaciones.count(), 1)
		self.assertEqual(periodo_futuro.delegaciones.count(), 1)
		self.assertIn('Las definiciones de períodos se conservaron', salida.getvalue())

	def test_comando_limpieza_elimina_reconocimientos_y_conserva_periodo(self):
		periodo = self.crear_periodo(
			'Período de prueba con reconocimiento', self.hoy, self.hoy + timedelta(days=10),
		)
		programacion = self.crear_programacion(
			periodo, self.hoy, self.hoy + timedelta(days=10),
		)
		from ficha_desempeno.models import Reconocimiento

		reconocimiento = Reconocimiento.objects.create(
			funcionario=self.funcionario,
			programacion=programacion,
			periodo=periodo,
			tipo=Reconocimiento.TIPO_FELICITACION,
			valor=5,
			motivo='Registro de prueba asociado',
			fecha=self.hoy,
		)
		snapshot = RendimientoPeriodoSnapshot.objects.create(
			programacion=programacion,
			funcionario=self.funcionario,
			funcionario_nombre=self.funcionario.nombre,
			funcionario_cargo=self.funcionario.cargo,
			delegacion_nombre=self.delegacion.nombre,
			periodo_nombre=periodo.nombre,
			fecha_inicio=self.hoy,
			fecha_cierre=self.hoy,
			maximo_computable=Decimal('100'),
			cumplimiento_items=Decimal('0'),
			ajustes_total=Decimal('5'),
			cumplimiento_total=Decimal('5'),
		)
		ajuste_snapshot = AjusteDesempenoSnapshot.objects.create(
			snapshot=snapshot,
			reconocimiento_origen=reconocimiento,
			tipo=reconocimiento.tipo,
			valor=reconocimiento.valor,
			motivo=reconocimiento.motivo,
			fecha=reconocimiento.fecha,
		)

		salida = StringIO()
		call_command('limpiar_programaciones_prueba', '--apply', stdout=salida)

		self.assertFalse(ProgramacionPeriodo.objects.filter(pk=programacion.pk).exists())
		self.assertFalse(InstanciaProgramacion.objects.filter(pk=programacion.instancia_id).exists())
		self.assertFalse(Reconocimiento.objects.filter(pk=reconocimiento.pk).exists())
		self.assertTrue(Periodo.objects.filter(pk=periodo.pk).exists())
		snapshot.refresh_from_db()
		ajuste_snapshot.refresh_from_db()
		self.assertIsNone(snapshot.programacion_id)
		self.assertIsNone(ajuste_snapshot.reconocimiento_origen_id)
		self.assertEqual(ajuste_snapshot.valor, Decimal('5'))
		self.assertIn('1 reconocimientos y 1 programaciones', salida.getvalue())

	def test_meta_pendiente_se_hereda_y_la_transicion_es_idempotente(self):
		inicio = self.hoy - timedelta(days=10)
		periodo_anterior = self.crear_periodo('Período anterior', inicio, inicio + timedelta(days=4))
		periodo_nuevo = self.crear_periodo('Período nuevo', inicio + timedelta(days=5), inicio + timedelta(days=19))
		meta_anterior = ItemMeta.objects.create(
			periodo=periodo_anterior,
			nombre='Meta pendiente',
			meta=10,
			ponderacion=40,
		)
		meta_anterior.roles.add(self.rol)
		meta_nueva = ItemMeta.objects.create(
			periodo=periodo_nuevo,
			nombre='Meta configurada nueva',
			meta=20,
			ponderacion=100,
		)
		meta_nueva.roles.add(self.rol)
		programacion_anterior = self.crear_programacion(
			periodo_anterior, inicio, inicio + timedelta(days=4),
			estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)
		programacion_nueva = self.crear_programacion(
			periodo_nuevo, inicio + timedelta(days=5), inicio + timedelta(days=19),
		)
		anterior = ItemDesempeno.objects.create(
			funcionario=self.funcionario,
			item_meta=meta_anterior,
			programacion=programacion_anterior,
			nombre=meta_anterior.nombre,
			meta=meta_anterior.meta,
			avance=3,
			ponderador=meta_anterior.ponderacion,
		)

		traspasados = iniciar_programacion(programacion_nueva, fecha=self.hoy, user=self.usuario)
		traspasado = ItemDesempeno.objects.get(programacion=programacion_nueva, heredado_de=anterior)
		self.assertEqual(traspasados, 1)
		self.assertIsNone(traspasado.item_meta)
		self.assertEqual(traspasado.avance, 3)
		self.assertEqual(traspasado.meta, 10)
		self.assertEqual(traspasado.ponderador, Decimal('28.57'))
		actual = ItemDesempeno.objects.get(programacion=programacion_nueva, item_meta=meta_nueva)
		self.assertEqual(actual.ponderador, Decimal('71.43'))
		self.assertEqual(traspasado.ponderador + actual.ponderador, Decimal('100.00'))
		anterior.refresh_from_db()
		self.assertFalse(anterior.estado)

		self.assertEqual(iniciar_programacion(programacion_nueva, fecha=self.hoy, user=self.usuario), 0)
		self.assertEqual(ItemDesempeno.objects.filter(programacion=programacion_nueva).count(), 2)

	def test_sincronizar_funcionario_normaliza_programacion_activa_con_periodo_inactivo(self):
		from ficha_desempeno.services import sincronizar_items_de_funcionario

		periodo = self.crear_periodo(
			'Definición reutilizable', self.hoy - timedelta(days=1), self.hoy + timedelta(days=9),
		)
		meta_heredada = ItemMeta.objects.create(
			periodo=periodo, nombre='Meta de cuarenta', meta=10, ponderacion=40,
		)
		meta_nueva = ItemMeta.objects.create(
			periodo=periodo, nombre='Meta de cien', meta=10, ponderacion=100,
		)
		meta_heredada.roles.add(self.rol)
		meta_nueva.roles.add(self.rol)
		programacion = self.crear_programacion(
			periodo,
			self.hoy - timedelta(days=1),
			self.hoy + timedelta(days=9),
			estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)

		sincronizar_items_de_funcionario(self.funcionario)

		items = list(ItemDesempeno.objects.filter(programacion=programacion).order_by('nombre'))
		self.assertEqual(
			{item.nombre: item.ponderador for item in items},
			{'Meta de cuarenta': Decimal('28.57'), 'Meta de cien': Decimal('71.43')},
		)
		self.assertEqual(sum(item.ponderador for item in items), Decimal('100.00'))
		meta_heredada.refresh_from_db()
		meta_nueva.refresh_from_db()
		self.assertEqual(meta_heredada.ponderacion, 40)
		self.assertEqual(meta_nueva.ponderacion, 100)

	def test_cierre_congela_items_ajustes_y_total_aplicando_tope(self):
		inicio = self.hoy - timedelta(days=10)
		periodo = self.crear_periodo(
			'Período histórico', inicio, self.hoy + timedelta(days=10),
		)
		periodo.maximo_computable = 80
		periodo.save(update_fields=['maximo_computable'])
		programacion = self.crear_programacion(
			periodo, inicio, self.hoy + timedelta(days=10),
			estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)
		meta_uno = ItemMeta.objects.create(
			periodo=periodo, nombre='Meta histórica uno', meta=10, ponderacion=30,
		)
		meta_dos = ItemMeta.objects.create(
			periodo=periodo, nombre='Meta histórica dos', meta=10, ponderacion=70,
		)
		meta_inactiva = ItemMeta.objects.create(
			periodo=periodo, nombre='Meta retirada', meta=10, ponderacion=100,
		)
		ItemDesempeno.objects.create(
			funcionario=self.funcionario, item_meta=meta_uno, programacion=programacion,
			nombre=meta_uno.nombre, meta=10, avance=15, ponderador=30,
		)
		ItemDesempeno.objects.create(
			funcionario=self.funcionario, item_meta=meta_dos, programacion=programacion,
			nombre=meta_dos.nombre, meta=10, avance=10, ponderador=70,
		)
		ItemDesempeno.objects.create(
			funcionario=self.funcionario, item_meta=meta_inactiva, programacion=programacion,
			nombre=meta_inactiva.nombre, meta=10, avance=10, ponderador=100, estado=False,
		)
		Reconocimiento.objects.create(
			funcionario=self.funcionario,
			tipo=Reconocimiento.TIPO_FELICITACION,
			valor=10,
			motivo='Reconocimiento dentro del período',
			fecha=self.hoy,
		)
		Reconocimiento.objects.create(
			funcionario=self.funcionario,
			tipo=Reconocimiento.TIPO_PENALIZACION,
			valor=-20,
			motivo='Penalización dentro del período',
			fecha=self.hoy,
		)
		Reconocimiento.objects.create(
			funcionario=self.funcionario,
			tipo=Reconocimiento.TIPO_FELICITACION,
			valor=50,
			motivo='Fuera del período',
			fecha=self.hoy + timedelta(days=11),
		)

		self.assertTrue(cerrar_programacion(programacion, fecha=self.hoy, user=self.usuario))

		snapshot = RendimientoPeriodoSnapshot.objects.get(
			programacion=programacion,
			funcionario=self.funcionario,
		)
		self.assertEqual(snapshot.maximo_computable, Decimal('80.00'))
		self.assertEqual(snapshot.cumplimiento_items, Decimal('115.00'))
		self.assertEqual(snapshot.ajustes_total, Decimal('-10.00'))
		self.assertEqual(snapshot.cumplimiento_total, Decimal('80.00'))
		self.assertEqual(snapshot.items.count(), 3)
		self.assertEqual(snapshot.ajustes.count(), 2)
		inactiva = snapshot.items.get(nombre=meta_inactiva.nombre)
		self.assertFalse(inactiva.activo)
		self.assertEqual(inactiva.resultado_ponderado, Decimal('0.00'))

		ItemDesempeno.objects.filter(
			funcionario=self.funcionario, item_meta=meta_uno,
		).update(avance=0)
		Reconocimiento.objects.filter(funcionario=self.funcionario).delete()
		snapshot.refresh_from_db()
		self.assertEqual(snapshot.items.get(nombre=meta_uno.nombre).avance, Decimal('15.00'))
		self.assertEqual(snapshot.ajustes.count(), 2)
		self.assertEqual(snapshot.cumplimiento_total, Decimal('80.00'))
		self.assertFalse(cerrar_programacion(programacion, fecha=self.hoy, user=self.usuario))
		self.assertEqual(RendimientoPeriodoSnapshot.objects.filter(programacion=programacion).count(), 1)

	def test_cierre_congela_semaforo_compromisos_y_evidencias_de_la_persona(self):
		inicio = self.hoy - timedelta(days=10)
		periodo = self.crear_periodo('Período con detalle personal', inicio, self.hoy + timedelta(days=10))
		programacion = self.crear_programacion(
			periodo, inicio, self.hoy + timedelta(days=10), estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)
		meta = ItemMeta.objects.create(periodo=periodo, nombre='Meta de evidencia', meta=5, ponderacion=100)
		SemaforoAjuste.objects.create(funcionario=self.funcionario, periodo=periodo, vacaciones=2)
		compromiso = Compromiso.objects.create(
			vecino='Vecino snapshot', telefono='+56911112222', territorio=self.delegacion,
			descripcion='Compromiso asignado al cierre', fecha_compromiso=self.hoy,
			responsable=self.usuario, estado=Compromiso.ESTADO_EN_PROCESO,
		)
		evidencia = Evidencia.objects.create(
			titulo='Evidencia de meta', responsable='Funcionario Programado', subido_por=self.usuario,
			delegacion=self.delegacion, item_meta=meta, fecha=self.hoy, imagen='legacy/evidencia.png',
			estado=Evidencia.ESTADO_RECHAZADA,
		)

		self.assertTrue(cerrar_programacion(programacion, fecha=self.hoy, user=self.usuario))

		snapshot = RendimientoPeriodoSnapshot.objects.get(programacion=programacion, funcionario=self.funcionario)
		self.assertEqual(snapshot.semaforo_esperado, Decimal('57.89'))
		self.assertEqual(snapshot.semaforo_estado, 'ROJO')
		self.assertEqual(snapshot.compromisos.count(), 1)
		self.assertEqual(snapshot.compromisos.get().compromiso_id_origen, compromiso.pk)
		self.assertEqual(snapshot.compromisos.get().estado, Compromiso.ESTADO_EN_PROCESO)
		self.assertEqual(snapshot.evidencias.count(), 1)
		self.assertEqual(snapshot.evidencias.get().evidencia_id_origen, evidencia.pk)
		self.assertEqual(snapshot.evidencias.get().estado, Evidencia.ESTADO_RECHAZADA)

		Compromiso.objects.filter(pk=compromiso.pk).update(estado=Compromiso.ESTADO_REALIZADO)
		Evidencia.objects.filter(pk=evidencia.pk).update(estado=Evidencia.ESTADO_ACEPTADA)
		snapshot.refresh_from_db()
		self.assertEqual(snapshot.compromisos.get().estado, Compromiso.ESTADO_EN_PROCESO)
		self.assertEqual(snapshot.evidencias.get().estado, Evidencia.ESTADO_RECHAZADA)

	def test_cierre_crea_snapshot_aunque_el_funcionario_no_tenga_items(self):
		inicio = self.hoy - timedelta(days=2)
		periodo = self.crear_periodo('Período sin ítems', inicio, self.hoy + timedelta(days=2))
		programacion = self.crear_programacion(
			periodo, inicio, self.hoy + timedelta(days=2), estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)

		self.assertTrue(cerrar_programacion(programacion, fecha=self.hoy, user=self.usuario))

		snapshot = RendimientoPeriodoSnapshot.objects.get(programacion=programacion, funcionario=self.funcionario)
		self.assertEqual(snapshot.items.count(), 0)
		self.assertEqual(snapshot.cumplimiento_total, Decimal('0.00'))

	def test_meta_repetida_hereda_configuracion_y_avance_bajo_umbral(self):
		inicio = self.hoy - timedelta(days=10)
		periodo_anterior = self.crear_periodo('Anterior repetición', inicio, inicio + timedelta(days=4))
		periodo_nuevo = self.crear_periodo('Nuevo repetición', inicio + timedelta(days=5), inicio + timedelta(days=19))
		meta_anterior = ItemMeta.objects.create(
			periodo=periodo_anterior, nombre='Informe mensual', meta=10, ponderacion=40,
		)
		meta_nueva = ItemMeta.objects.create(
			periodo=periodo_nuevo, nombre='  INFORME   MENSUAL ', meta=20, ponderacion=100,
		)
		meta_anterior.roles.add(self.rol)
		meta_nueva.roles.add(self.rol)
		programacion_anterior = self.crear_programacion(
			periodo_anterior, inicio, inicio + timedelta(days=4),
			estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)
		programacion_nueva = self.crear_programacion(
			periodo_nuevo, inicio + timedelta(days=5), inicio + timedelta(days=19),
		)
		anterior = ItemDesempeno.objects.create(
			funcionario=self.funcionario,
			item_meta=meta_anterior,
			programacion=programacion_anterior,
			nombre=meta_anterior.nombre,
			meta=meta_anterior.meta,
			avance=7,
			ponderador=meta_anterior.ponderacion,
		)

		iniciar_programacion(programacion_nueva, fecha=self.hoy, user=self.usuario)

		actual = ItemDesempeno.objects.get(programacion=programacion_nueva, item_meta=meta_nueva)
		self.assertEqual(actual.meta, 10)
		self.assertEqual(actual.avance, 7)
		self.assertEqual(actual.ponderador, Decimal('100.00'))
		self.assertEqual(actual.heredado_de_id, anterior.pk)
		self.assertTrue(ItemDesempeno.objects.filter(
			programacion=programacion_nueva,
			heredado_de=anterior,
		).exists())

	def test_item_completado_no_reemplaza_configuracion_del_periodo_nuevo(self):
		inicio = self.hoy - timedelta(days=10)
		periodo_anterior = self.crear_periodo('Período anterior completado', inicio, inicio + timedelta(days=4))
		periodo_nuevo = self.crear_periodo('Período nuevo completado', inicio + timedelta(days=5), inicio + timedelta(days=19))
		meta_anterior = ItemMeta.objects.create(
			periodo=periodo_anterior, nombre='Cierre mensual', meta=10, ponderacion=100,
		)
		meta_nueva = ItemMeta.objects.create(
			periodo=periodo_nuevo, nombre='Cierre mensual', meta=20, ponderacion=75,
		)
		meta_nueva_adicional = ItemMeta.objects.create(
			periodo=periodo_nuevo, nombre='Nueva gestión', meta=5, ponderacion=25,
		)
		meta_anterior.roles.add(self.rol)
		meta_nueva.roles.add(self.rol)
		meta_nueva_adicional.roles.add(self.rol)
		programacion_anterior = self.crear_programacion(
			periodo_anterior, inicio, inicio + timedelta(days=4),
			estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)
		programacion_nueva = self.crear_programacion(
			periodo_nuevo, inicio + timedelta(days=5), inicio + timedelta(days=19),
		)
		anterior = ItemDesempeno.objects.create(
			funcionario=self.funcionario,
			item_meta=meta_anterior,
			programacion=programacion_anterior,
			nombre=meta_anterior.nombre,
			meta=meta_anterior.meta,
			avance=8,
			ponderador=meta_anterior.ponderacion,
		)

		traspasados = iniciar_programacion(programacion_nueva, fecha=self.hoy, user=self.usuario)

		self.assertEqual(traspasados, 0)
		actual = ItemDesempeno.objects.get(programacion=programacion_nueva, item_meta=meta_nueva)
		adicional = ItemDesempeno.objects.get(
			programacion=programacion_nueva,
			item_meta=meta_nueva_adicional,
		)
		self.assertEqual(actual.avance, 0)
		self.assertEqual(actual.meta, 20)
		self.assertEqual(actual.ponderador, Decimal('75'))
		self.assertEqual(adicional.avance, 0)
		self.assertEqual(adicional.ponderador, Decimal('25'))
		anterior.refresh_from_db()
		self.assertFalse(anterior.estado)

	def test_nombre_igual_con_roles_distintos_se_conserva_como_item_heredado(self):
		inicio = self.hoy - timedelta(days=10)
		segundo_rol = rol.objects.create(nombre='Segundo rol de prueba', descripcion='Rol adicional')
		UserRole.objects.create(user=self.usuario, rol=segundo_rol)
		periodo_anterior = self.crear_periodo('Período con rol original', inicio, inicio + timedelta(days=4))
		periodo_nuevo = self.crear_periodo('Período con rol ampliado', inicio + timedelta(days=5), inicio + timedelta(days=19))
		meta_anterior = ItemMeta.objects.create(
			periodo=periodo_anterior, nombre='Revisión de expedientes', meta=10, ponderacion=40,
		)
		meta_nueva = ItemMeta.objects.create(
			periodo=periodo_nuevo, nombre='Revisión de expedientes', meta=20, ponderacion=100,
		)
		meta_anterior.roles.add(self.rol)
		meta_nueva.roles.add(self.rol, segundo_rol)
		programacion_anterior = self.crear_programacion(
			periodo_anterior, inicio, inicio + timedelta(days=4),
			estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)
		programacion_nueva = self.crear_programacion(
			periodo_nuevo, inicio + timedelta(days=5), inicio + timedelta(days=19),
		)
		anterior = ItemDesempeno.objects.create(
			funcionario=self.funcionario,
			item_meta=meta_anterior,
			programacion=programacion_anterior,
			nombre=meta_anterior.nombre,
			meta=meta_anterior.meta,
			avance=3,
			ponderador=meta_anterior.ponderacion,
		)

		traspasados = iniciar_programacion(programacion_nueva, fecha=self.hoy, user=self.usuario)

		self.assertEqual(traspasados, 1)
		heredado = ItemDesempeno.objects.get(programacion=programacion_nueva, heredado_de=anterior)
		actual = ItemDesempeno.objects.get(programacion=programacion_nueva, item_meta=meta_nueva)
		self.assertIsNone(heredado.item_meta)
		self.assertEqual(heredado.avance, 3)
		self.assertEqual(actual.avance, 0)
		self.assertEqual(heredado.ponderador, Decimal('28.57'))
		self.assertEqual(actual.ponderador, Decimal('71.43'))

	def test_cambios_de_plantilla_se_aplican_a_instancias_activas_y_futuras(self):
		from ficha_desempeno.services import sincronizar_items_del_periodo

		inicio = self.hoy - timedelta(days=10)
		periodo = self.crear_periodo(
			'Plantilla compartida', inicio, inicio + timedelta(days=19),
		)
		meta = ItemMeta.objects.create(
			periodo=periodo, nombre='Meta de plantilla', meta=10, ponderacion=100,
		)
		meta.roles.add(self.rol)
		activa = self.crear_programacion(
			periodo,
			inicio,
			self.hoy + timedelta(days=2),
			estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)
		futura = self.crear_programacion(
			periodo,
			self.hoy + timedelta(days=3),
			self.hoy + timedelta(days=12),
		)
		item_activo = ItemDesempeno.objects.create(
			funcionario=self.funcionario,
			item_meta=meta,
			programacion=activa,
			nombre=meta.nombre,
			meta=meta.meta,
			avance=5,
			ponderador=meta.ponderacion,
		)

		meta.meta = 20
		meta.save(update_fields=['meta'])
		sincronizar_items_del_periodo(periodo)

		item_activo.refresh_from_db()
		self.assertEqual(item_activo.meta, 20)
		self.assertFalse(ItemDesempeno.objects.filter(programacion=futura).exists())
		self.assertEqual(
			iniciar_programacion(futura, fecha=self.hoy, user=self.usuario),
			1,
		)
		item_futuro = ItemDesempeno.objects.get(programacion=futura, item_meta=meta)
		self.assertEqual(item_futuro.meta, 20)
		self.assertEqual(item_futuro.avance, 5)

	def test_periodo_cerrado_traspasa_items_incompletos_segun_snapshot(self):
		inicio = self.hoy - timedelta(days=10)
		periodo_anterior = self.crear_periodo('Período cerrado origen', inicio, inicio + timedelta(days=4))
		periodo_nuevo = self.crear_periodo('Período posterior', inicio + timedelta(days=5), inicio + timedelta(days=19))
		meta_anterior = ItemMeta.objects.create(
			periodo=periodo_anterior, nombre='Informe trimestral', meta=10, ponderacion=100,
		)
		meta_nueva = ItemMeta.objects.create(
			periodo=periodo_nuevo, nombre='Informe trimestral', meta=20, ponderacion=100,
		)
		meta_anterior.roles.add(self.rol)
		meta_nueva.roles.add(self.rol)
		programacion_anterior = self.crear_programacion(
			periodo_anterior, inicio, inicio + timedelta(days=4),
			estado=ProgramacionPeriodo.ESTADO_ACTIVO,
		)
		programacion_nueva = self.crear_programacion(
			periodo_nuevo, inicio + timedelta(days=5), inicio + timedelta(days=19),
		)
		anterior = ItemDesempeno.objects.create(
			funcionario=self.funcionario,
			item_meta=meta_anterior,
			programacion=programacion_anterior,
			nombre=meta_anterior.nombre,
			meta=meta_anterior.meta,
			avance=4,
			ponderador=100,
		)
		cerrar_programacion(programacion_anterior, fecha=inicio + timedelta(days=4), user=self.usuario)

		traspasados = iniciar_programacion(programacion_nueva, fecha=self.hoy, user=self.usuario)

		self.assertEqual(traspasados, 1)
		actual = ItemDesempeno.objects.get(programacion=programacion_nueva, item_meta=meta_nueva)
		self.assertEqual(actual.avance, 4)
		self.assertEqual(actual.meta, 10)
		self.assertEqual(actual.heredado_de_id, anterior.pk)
		self.assertEqual(actual.ponderador, Decimal('100.00'))
