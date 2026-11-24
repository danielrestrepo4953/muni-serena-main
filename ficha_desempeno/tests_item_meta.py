from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from configurarMetasApp.models import ItemMeta, Periodo
from configurarMetasApp.services import avance_item_meta
from gestion_institucional.models import Delegacion
from gestorPeriodosApp.models import InstanciaProgramacion, ProgramacionPeriodo
from rolCRUDApp.models import UserRole, rol

from .forms import ItemDesempenoForm
from .models import Funcionario, ItemDesempeno
from .services import calcular_ponderadores_normalizados

User = get_user_model()


class ItemDesempenoMetaTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Meta Test', encargado='Encargado',
            direccion='Calle 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.periodo = Periodo.objects.create(nombre='Período meta test')
        self.item_meta = ItemMeta.objects.create(
            periodo=self.periodo, nombre='Ítem meta test', meta=10, ponderacion=100,
        )
        self.funcionario = Funcionario.objects.create(
            nombre='Funcionario Meta', cargo='Funcionario', delegacion=self.delegacion,
        )

    def _datos(self):
        return {
            'item_meta': self.item_meta.pk,
            'nombre': 'Ítem desempeño',
            'meta': 10,
            'avance': 0,
            'ponderador': 100,
        }

    def test_formulario_asocia_item_meta(self):
        form = ItemDesempenoForm(data=self._datos(), funcionario=self.funcionario)
        self.assertTrue(form.is_valid(), form.errors)
        item = form.save(commit=False)
        item.funcionario = self.funcionario
        item.save()
        self.assertEqual(item.item_meta, self.item_meta)

    def test_normaliza_pesos_guardados_con_suma_exacta(self):
        primero = ItemDesempeno.objects.create(
            funcionario=self.funcionario, nombre='Meta heredada', meta=10, ponderador=40,
        )
        segundo = ItemDesempeno.objects.create(
            funcionario=self.funcionario, nombre='Meta nueva', meta=10, ponderador=100,
        )

        normalizados = calcular_ponderadores_normalizados([primero, segundo])

        self.assertEqual(normalizados[primero.pk], Decimal('28.57'))
        self.assertEqual(normalizados[segundo.pk], Decimal('71.43'))
        self.assertEqual(sum(normalizados.values()), Decimal('100.00'))

    def test_comando_normaliza_existentes_solo_con_apply_y_no_cambia_item_meta(self):
        otra_meta = ItemMeta.objects.create(
            periodo=self.periodo, nombre='Otra meta configurada', meta=20, ponderacion=100,
        )
        heredado = ItemDesempeno.objects.create(
            funcionario=self.funcionario,
            item_meta=self.item_meta,
            nombre='Meta heredada',
            meta=10,
            ponderador=40,
        )
        nuevo = ItemDesempeno.objects.create(
            funcionario=self.funcionario,
            item_meta=otra_meta,
            nombre='Meta nueva',
            meta=20,
            ponderador=100,
        )

        call_command('normalizar_ponderadores_periodos', stdout=StringIO())
        heredado.refresh_from_db()
        nuevo.refresh_from_db()
        self.assertEqual(heredado.ponderador, 40)
        self.assertEqual(nuevo.ponderador, 100)

        call_command('normalizar_ponderadores_periodos', apply=True, stdout=StringIO())
        heredado.refresh_from_db()
        nuevo.refresh_from_db()
        self.item_meta.refresh_from_db()
        otra_meta.refresh_from_db()
        self.assertEqual(heredado.ponderador, Decimal('28.57'))
        self.assertEqual(nuevo.ponderador, Decimal('71.43'))
        self.assertEqual(heredado.ponderador + nuevo.ponderador, Decimal('100.00'))
        self.assertEqual(self.item_meta.ponderacion, 100)
        self.assertEqual(otra_meta.ponderacion, 100)

    def test_comando_se_detiene_sin_cambios_si_un_grupo_suma_cero(self):
        from django.core.management.base import CommandError

        primera = ItemDesempeno.objects.create(
            funcionario=self.funcionario,
            item_meta=self.item_meta,
            nombre='Ponderador cero uno',
            meta=10,
            ponderador=0,
        )
        segunda = ItemDesempeno.objects.create(
            funcionario=self.funcionario,
            item_meta=self.item_meta,
            nombre='Ponderador cero dos',
            meta=10,
            ponderador=0,
        )
        with self.assertRaises(CommandError):
            call_command('normalizar_ponderadores_periodos', apply=True, stdout=StringIO(), stderr=StringIO())

        primera.refresh_from_db()
        segunda.refresh_from_db()
        self.assertEqual(primera.ponderador, 0)
        self.assertEqual(segunda.ponderador, 0)

    def test_comando_normaliza_items_vinculados_a_programacion(self):
        self.periodo.delegaciones.add(self.delegacion)
        instancia = InstanciaProgramacion.objects.create(periodo=self.periodo, numero=1)
        programacion = ProgramacionPeriodo.objects.create(
            periodo=self.periodo,
            instancia=instancia,
            delegacion=self.delegacion,
            fecha_inicio='2026-01-01',
            fecha_fin='2026-03-31',
        )
        heredado = ItemDesempeno.objects.create(
            funcionario=self.funcionario,
            item_meta=self.item_meta,
            programacion=programacion,
            nombre='Meta heredada programada',
            meta=10,
            ponderador=40,
        )
        nuevo = ItemDesempeno.objects.create(
            funcionario=self.funcionario,
            item_meta=self.item_meta,
            programacion=programacion,
            nombre='Meta nueva programada',
            meta=20,
            ponderador=100,
        )

        call_command('normalizar_ponderadores_periodos', apply=True, stdout=StringIO())

        heredado.refresh_from_db()
        nuevo.refresh_from_db()
        self.assertEqual(heredado.ponderador, Decimal('28.57'))
        self.assertEqual(nuevo.ponderador, Decimal('71.43'))
        self.assertEqual(heredado.ponderador + nuevo.ponderador, Decimal('100.00'))

    def test_no_permite_duplicar_item_meta_en_la_misma_ficha(self):
        ItemDesempeno.objects.create(
            funcionario=self.funcionario,
            item_meta=self.item_meta,
            nombre='Ítem existente',
            meta=10,
            ponderador=100,
        )
        form = ItemDesempenoForm(data=self._datos(), funcionario=self.funcionario)
        self.assertFalse(form.is_valid())
        self.assertIn('item_meta', form.errors)

    def test_sincronizacion_preserva_avance_y_retira_sin_borrar(self):
        from .services import sincronizar_items_del_periodo

        usuario = User.objects.create_user(
            username='metasincronizada', email='metasincronizada@example.org',
            password='Municipal@2026Segura',
        )
        rol_usuario = rol.objects.create(nombre='Rol de sincronización', descripcion='Prueba')
        UserRole.objects.create(user=usuario, rol=rol_usuario)
        self.funcionario.cuenta = usuario
        self.funcionario.save(update_fields=['cuenta'])
        self.periodo.delegaciones.add(self.delegacion)
        self.item_meta.roles.add(rol_usuario)

        sincronizar_items_del_periodo(self.periodo)
        desempeno = ItemDesempeno.objects.get(funcionario=self.funcionario, item_meta=self.item_meta)
        desempeno.avance = 7
        desempeno.save(update_fields=['avance'])

        self.item_meta.meta = Decimal('20')
        self.item_meta.save(update_fields=['meta'])
        sincronizar_items_del_periodo(self.periodo)
        desempeno.refresh_from_db()
        self.assertEqual(desempeno.meta, 20)
        self.assertEqual(desempeno.avance, 7)

        self.item_meta.roles.remove(rol_usuario)
        sincronizar_items_del_periodo(self.periodo)
        desempeno.refresh_from_db()
        self.assertFalse(desempeno.estado)
        self.assertEqual(desempeno.avance, 7)
        self.assertTrue(ItemDesempeno.objects.filter(pk=desempeno.pk).exists())
        self.assertEqual(avance_item_meta(self.item_meta), 0)

    def test_comando_legacy_previsualiza_y_desactiva_sin_borrar(self):
        legacy = ItemDesempeno.objects.create(
            funcionario=self.funcionario,
            nombre='Actividad legacy',
            meta=40,
            avance=12,
            ponderador=Decimal('33.33'),
        )
        vinculado = ItemDesempeno.objects.create(
            funcionario=self.funcionario,
            item_meta=self.item_meta,
            nombre=self.item_meta.nombre,
            meta=self.item_meta.meta,
            avance=3,
            ponderador=self.item_meta.ponderacion,
        )

        salida = StringIO()
        call_command('desactivar_items_legacy', stdout=salida)
        legacy.refresh_from_db()
        self.assertIn('Vista previa solamente', salida.getvalue())
        self.assertTrue(legacy.estado)

        call_command('desactivar_items_legacy', '--apply', stdout=StringIO())
        legacy.refresh_from_db()
        vinculado.refresh_from_db()
        self.assertFalse(legacy.estado)
        self.assertEqual(legacy.avance, 12)
        self.assertTrue(ItemDesempeno.objects.filter(pk=legacy.pk).exists())
        self.assertTrue(vinculado.estado)
