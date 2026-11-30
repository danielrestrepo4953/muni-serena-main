from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from gestion_institucional.models import Delegacion
from rolCRUDApp.models import UserRole, permiso, rol
from vecinosApp.models import Vecino
from .models import ResumenDelegacion

User = get_user_model()


class ColorAvanceMetaTests(SimpleTestCase):
	def test_avance_meta_uses_traffic_light_thresholds(self):
		cases = (
			('80.00', 'success'),
			('60.00', 'warning'),
			('59.99', 'danger'),
		)
		for percentage, expected_color in cases:
			with self.subTest(percentage=percentage):
				summary = ResumenDelegacion(avance_meta=Decimal(percentage))
				self.assertEqual(summary.color_avance_meta, expected_color)


class ResumenAislamientoTests(TestCase):
	"""El resumen calcula sólo los datos de las delegaciones visibles para la cuenta."""

	def setUp(self):
		self.delegacion_a = Delegacion.objects.create(
			nombre='Resumen A', encargado='Ana A', direccion='Calle A 1', tipo=Delegacion.TIPO_URBANA,
		)
		self.delegacion_b = Delegacion.objects.create(
			nombre='Resumen B', encargado='Beto B', direccion='Calle B 1', tipo=Delegacion.TIPO_URBANA,
		)
		self.user = User.objects.create_user(
			username='resuser', email='res@example.org', password='Municipal@2026Segura',
		)
		perfil = self.user.security_profile
		perfil.correo_verificado = True
		perfil.delegacion = self.delegacion_a
		perfil.save(update_fields=['correo_verificado', 'delegacion'])
		cargo = rol.objects.create(nombre='Resumen rol', descripcion='Ve resumen')
		cargo.permisos.add(*permiso.objects.filter(codigo='resumen.view'))
		UserRole.objects.create(user=self.user, rol=cargo)
		self.client.force_login(self.user)

		Vecino.objects.create(
			nombre='Vecino A', rut='11.111.111-1', direccion='Calle A 2', telefono='+56911111111',
			territorio=self.delegacion_a,
		)
		Vecino.objects.create(
			nombre='Vecino B', rut='22.222.222-2', direccion='Calle B 2', telefono='+56922222222',
			territorio=self.delegacion_b,
		)

	def test_filas_solo_incluyen_la_propia_delegacion(self):
		respuesta = self.client.get(reverse('resumen_general'))
		filas = respuesta.context['filas']
		self.assertEqual([fila['delegacion'].pk for fila in filas], [self.delegacion_a.pk])

	def test_kpis_cuentan_solo_lo_visible(self):
		respuesta = self.client.get(reverse('resumen_general'))
		kpis = {kpi['etiqueta']: kpi['valor'] for kpi in respuesta.context['kpis']}
		self.assertEqual(kpis['Delegaciones monitoreadas'], 1)
		self.assertEqual(kpis['Vecinos registrados'], 1)

	def test_filtro_consulta_programacion_de_medicion(self):
		from datetime import timedelta

		from django.utils import timezone

		from agenda_colectiva.models import Compromiso
		from configurarMetasApp.models import Periodo
		from gestorPeriodosApp.models import InstanciaProgramacion, ProgramacionPeriodo

		hoy = timezone.localdate()
		for indice in range(2):
			inicio = hoy + timedelta(days=indice * 30)
			periodo = Periodo.objects.create(
				nombre=f'Medición {indice}', fecha_inicio=inicio, fecha_fin=inicio + timedelta(days=15),
			)
			instancia = InstanciaProgramacion.objects.create(periodo=periodo, numero=1)
			programacion = ProgramacionPeriodo.objects.create(
				periodo=periodo, instancia=instancia, delegacion=self.delegacion_a,
				fecha_inicio=periodo.fecha_inicio, fecha_fin=periodo.fecha_fin,
			)
			Compromiso.objects.create(
				territorio=self.delegacion_a, vecino='Vecino de prueba', descripcion='Compromiso de prueba',
				fecha_compromiso=periodo.fecha_fin, programacion=programacion,
			)
		respuesta = self.client.get(reverse('resumen_general'), {'periodo': periodo.pk})
		self.assertEqual(respuesta.context['periodo_actual'], periodo)
		self.assertEqual(respuesta.context['filas'][0]['compromisos'], 1)
