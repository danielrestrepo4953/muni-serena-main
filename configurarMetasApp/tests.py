from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from auditoriaApp.models import RegistroAuditoria
from gestion_institucional.models import Delegacion
from rolCRUDApp.models import rol
from .models import ItemMeta, Periodo

User = get_user_model()


class EditarPeriodoPreservaItemsTests(TestCase):
    """Editar el período no debe borrar/recrear los ítems (ni ensuciar la auditoría)."""

    def setUp(self):
        self.admin = User.objects.create_superuser(
            username='metas_admin', email='metas_admin@example.org', password='Municipal@2026Segura',
        )
        self.admin.security_profile.correo_verificado = True
        self.admin.security_profile.save(update_fields=['correo_verificado'])
        self.client.force_login(self.admin)

        self.rol1 = rol.objects.create(nombre='Gestor de prueba', descripcion='Rol para pruebas')
        self.rol2 = rol.objects.create(nombre='Supervisor de prueba', descripcion='Segundo rol para pruebas')
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación metas test', encargado='Encargado metas', direccion='Calle Metas 1',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.otra_delegacion = Delegacion.objects.create(
            nombre='Delegación metas test dos', encargado='Encargado metas dos', direccion='Calle Metas 2',
            tipo=Delegacion.TIPO_URBANA,
        )
        self.periodo = Periodo.objects.create(nombre='Período original', estado=Periodo.ESTADO_ACTIVO)
        self.periodo.delegaciones.add(self.delegacion)
        self.item1 = ItemMeta.objects.create(
            periodo=self.periodo, nombre='Ítem uno', meta=Decimal('10'), ponderacion=Decimal('60'),
        )
        self.item2 = ItemMeta.objects.create(
            periodo=self.periodo, nombre='Ítem dos', meta=Decimal('20'), ponderacion=Decimal('40'),
        )
        self.item1.roles.add(self.rol1)
        self.item2.roles.add(self.rol1)

    def _datos(self, nombre_periodo):
        return {
            'nombre': nombre_periodo,
            'estado': Periodo.ESTADO_ACTIVO,
            'umbral_minimo_cumplimiento': '80',
            'maximo_computable': '100',
            'semaforo_verde': '80',
            'semaforo_ambar': '60',
            'form-TOTAL_FORMS': '2',
            'form-INITIAL_FORMS': '2',
            'form-MIN_NUM_FORMS': '0',
            'form-MAX_NUM_FORMS': '1000',
            'form-0-id': str(self.item1.pk),
            'form-0-roles': str(self.rol1.pk),
            'form-0-nombre': self.item1.nombre,
            'form-0-descripcion': self.item1.descripcion,
            'form-0-meta': str(self.item1.meta),
            'form-0-ponderacion': str(self.item1.ponderacion),
            'form-0-estado': 'on',
            'form-1-id': str(self.item2.pk),
            'form-1-roles': str(self.rol1.pk),
            'form-1-nombre': self.item2.nombre,
            'form-1-descripcion': self.item2.descripcion,
            'form-1-meta': str(self.item2.meta),
            'form-1-ponderacion': str(self.item2.ponderacion),
            'form-1-estado': 'on',
        }

    def test_editar_periodo_no_agrega_una_fila_vacia(self):
        respuesta = self.client.get(reverse('editar_periodo', args=[self.periodo.pk]))

        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, 'id="periodo-trimestral"')
        self.assertNotContains(respuesta, 'id="id_fecha_inicio"')
        self.assertNotContains(respuesta, 'id="id_delegaciones_0"')
        self.assertContains(respuesta, 'type="checkbox"')
        item_formset = respuesta.context['item_formset']
        self.assertEqual(item_formset.total_form_count(), 2)
        self.assertEqual(item_formset.initial_form_count(), 2)

    def test_editar_periodo_asigna_todas_las_delegaciones_sin_selector(self):
        datos = self._datos('Período compartido')

        respuesta = self.client.post(reverse('editar_periodo', args=[self.periodo.pk]), datos)

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(
            set(self.periodo.delegaciones.values_list('pk', flat=True)),
            {self.delegacion.pk, self.otra_delegacion.pk},
        )

    def test_editar_periodo_reemplaza_la_asignacion_anterior_por_todas(self):
        otro_periodo = Periodo.objects.create(
            nombre='Período activo existente', estado=Periodo.ESTADO_ACTIVO,
        )
        otro_periodo.delegaciones.add(self.otra_delegacion)
        datos = self._datos('Período con conflicto')

        respuesta = self.client.post(reverse('editar_periodo', args=[self.periodo.pk]), datos)

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(
            set(self.periodo.delegaciones.values_list('pk', flat=True)),
            {self.delegacion.pk, self.otra_delegacion.pk},
        )

    def test_renombrar_periodo_no_borra_los_items(self):
        respuesta = self.client.post(
            reverse('editar_periodo', args=[self.periodo.pk]), self._datos('Período renombrado'),
        )
        self.assertEqual(respuesta.status_code, 302)

        self.periodo.refresh_from_db()
        self.assertEqual(self.periodo.nombre, 'Período renombrado')

        pks = set(ItemMeta.objects.filter(periodo=self.periodo).values_list('pk', flat=True))
        self.assertEqual(pks, {self.item1.pk, self.item2.pk})
        self.assertEqual(ItemMeta.objects.filter(periodo=self.periodo).count(), 2)

        eliminaciones = RegistroAuditoria.objects.filter(evento__startswith='Eliminación')
        self.assertFalse(eliminaciones.exists(), list(eliminaciones.values_list('evento', flat=True)))

        # Renombrar el período no debe declarar "ítems definidos".
        self.assertFalse(
            RegistroAuditoria.objects.filter(evento__startswith='Ítems de metas definidos').exists(),
        )

    def test_cambiar_un_item_si_registra_items_definidos(self):
        datos = self._datos('Período con ítem editado')
        datos['form-1-nombre'] = 'Ítem dos renombrado'
        respuesta = self.client.post(reverse('editar_periodo', args=[self.periodo.pk]), datos)
        self.assertEqual(respuesta.status_code, 302)

        self.assertTrue(
            RegistroAuditoria.objects.filter(evento__startswith='Ítems de metas definidos').exists(),
        )

    def test_asignaciones_y_ponderaciones_se_guardan_por_rol(self):
        datos = self._datos('Período con metas por rol')
        datos['form-0-ponderacion'] = '100'
        datos['form-1-ponderacion'] = '100'
        datos['form-1-roles'] = str(self.rol2.pk)

        respuesta = self.client.post(reverse('editar_periodo', args=[self.periodo.pk]), datos)
        self.assertEqual(respuesta.status_code, 302)

        self.item1.refresh_from_db()
        self.item2.refresh_from_db()
        self.assertEqual(set(self.item1.roles.values_list('pk', flat=True)), {self.rol1.pk})
        self.assertEqual(set(self.item2.roles.values_list('pk', flat=True)), {self.rol2.pk})
        self.assertEqual(self.item1.ponderacion, Decimal('100'))
        self.assertEqual(self.item2.ponderacion, Decimal('100'))

    def test_rechaza_ponderacion_incompleta_para_un_rol(self):
        datos = self._datos('Período con ponderación incompleta')
        datos['form-1-ponderacion'] = '30'

        respuesta = self.client.post(reverse('editar_periodo', args=[self.periodo.pk]), datos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Gestor de prueba: 90%')
        self.item2.refresh_from_db()
        self.assertEqual(self.item2.ponderacion, Decimal('40'))

    def test_quitar_un_item_lo_retira_sin_eliminar_el_historial(self):
        datos = self._datos('Período con un ítem')
        datos['form-0-ponderacion'] = '100'
        datos['form-1-DELETE'] = 'on'
        respuesta = self.client.post(reverse('editar_periodo', args=[self.periodo.pk]), datos)
        self.assertEqual(respuesta.status_code, 302)

        self.item2.refresh_from_db()
        self.assertFalse(self.item2.estado)
        activos = list(
            ItemMeta.objects.filter(periodo=self.periodo, estado=True).values_list('pk', flat=True)
        )
        self.assertEqual(activos, [self.item1.pk])
        self.assertTrue(ItemMeta.objects.filter(pk=self.item2.pk).exists())
