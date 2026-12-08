"""Reglas unitarias de los mantenedores, sin acceso a la base de datos."""

from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db.models import Model
from django.test import SimpleTestCase

from catalogosApp.forms import SubAtencionForm, TipoAtencionForm
from catalogosApp.models import SubAtencion, TipoAtencion
from gestion_institucional.delegados import validar_titular
from gestorPeriodosApp.forms import ProgramacionGlobalForm
from rolCRUDApp.forms import RolForm
from rolCRUDApp.permisos import permiso_de_administracion
from usuariosCRUDApp.forms import CuentaForm, _base_username
from vecinosApp.forms import VecinoForm


class RolesUnitarios(SimpleTestCase):
    def test_rol_omite_items_de_meta_deprecados(self):
        self.assertNotIn('items', RolForm.base_fields)
        self.assertIn('permisos', RolForm.base_fields)

    def test_permiso_de_administracion_web_se_limita_a_su_modulo(self):
        self.assertEqual(permiso_de_administracion('actividades.edit'), 'actividades.manage')
        self.assertEqual(permiso_de_administracion('agenda.delete'), 'agenda.manage')

    def test_permiso_movil_no_se_deriva_de_permisos_web(self):
        self.assertIsNone(permiso_de_administracion('movil.actividades_editar_propias'))
        self.assertIsNone(permiso_de_administracion('acceso.vision_global'))


class UsuariosUnitarios(SimpleTestCase):
    def test_nombre_de_usuario_normaliza_tildes_y_separadores(self):
        self.assertEqual(_base_username('Álvaro', 'Muñoz-Pérez'), 'alvaromunozperez')

    def test_nombre_de_usuario_tiene_respaldo_y_limite(self):
        self.assertEqual(_base_username('123', None), 'usuario')
        self.assertEqual(_base_username('Á' * 40, 'Pérez'), 'a' * 30)

    def test_correo_de_cuenta_rechaza_dominio_sin_extension(self):
        campo = CuentaForm().fields['email']
        with self.assertRaises(ValidationError):
            campo.clean('ana@municipio')
        self.assertEqual(campo.clean('ana@example.org'), 'ana@example.org')


class DelegacionesUnitarias(SimpleTestCase):
    def test_titular_se_puede_conservar_o_asignar_en_delegacion_vacia(self):
        for titular_id in (None, 7):
            with self.subTest(titular_id=titular_id):
                delegacion = SimpleNamespace(delegado_id=titular_id)
                self.assertIsNone(validar_titular(delegacion, 7))

    def test_no_permite_sustituir_titular_sin_retirarlo(self):
        delegacion = SimpleNamespace(delegado_id=7)
        with self.assertRaisesMessage(ValidationError, 'Esta delegación ya tiene un delegado'):
            validar_titular(delegacion, 8)


class ProgramacionPeriodosUnitaria(SimpleTestCase):
    def comprobar_formulario(self, **cambios):
        datos = {
            'nuevo_periodo_nombre': 'Gestión municipal',
            'fecha_inicio': '2026-12-08',
            'fecha_fin': '2027-03-08',
            **cambios,
        }
        with patch('gestorPeriodosApp.forms.timezone.localdate', return_value=date(2026, 12, 8)):
            formulario = ProgramacionGlobalForm(datos)
            formulario.is_valid()
        return formulario

    def test_hoy_es_valido_y_se_aplican_porcentajes_por_defecto(self):
        formulario = self.comprobar_formulario()
        self.assertFalse(formulario.errors)
        datos = formulario.cleaned_data
        self.assertEqual(
            (datos['umbral_minimo_cumplimiento'], datos['maximo_computable'],
             datos['semaforo_verde'], datos['semaforo_ambar']),
            (80, 150, 80, 60),
        )

    def test_inicio_pasado_y_termino_no_posterior_se_rechazan(self):
        for cambios, campo in (
            ({'fecha_inicio': '2026-12-07'}, 'fecha_inicio'),
            ({'fecha_fin': '2026-12-08'}, 'fecha_fin'),
            ({'fecha_fin': '2026-12-07'}, 'fecha_fin'),
        ):
            with self.subTest(cambios=cambios):
                self.assertIn(campo, self.comprobar_formulario(**cambios).errors)

    def test_rechaza_semaforo_y_tope_inconsistentes(self):
        formulario = self.comprobar_formulario(semaforo_verde='70', semaforo_ambar='70',
                                               umbral_minimo_cumplimiento='80', maximo_computable='60')
        self.assertEqual(set(formulario.errors), {'semaforo_ambar', 'maximo_computable'})

    def test_no_se_acepta_reutilizar_o_copiar_periodos(self):
        for campo in ('periodo', 'clonar_items_de'):
            with self.subTest(campo=campo):
                formulario = self.comprobar_formulario(**{campo: '4'})
                self.assertIn('Configura un período nuevo', formulario.non_field_errors()[0])


class TiposAtencionUnitarios(SimpleTestCase):
    def test_nombre_de_tipo_es_obligatorio_y_tiene_maximo(self):
        campo = TipoAtencionForm().fields['nombre']
        self.assertEqual(campo.clean('  Orientación municipal  '), 'Orientación municipal')
        for nombre in ('', 'Orientación municipal ' * 6):
            with self.subTest(nombre=nombre), self.assertRaises(ValidationError):
                campo.clean(nombre)

    def test_unidad_y_descripcion_son_opcionales(self):
        campos = TipoAtencionForm().fields
        self.assertIsNone(campos['unidad'].clean(''))
        self.assertEqual(campos['descripcion'].clean(''), '')

    def test_codigo_de_tipo_se_genera_y_se_conserva_al_editar(self):
        tipo = TipoAtencion(nombre='Orientación municipal')
        with patch('catalogosApp.models.generar_codigo', return_value='TAT-PRUEBA') as generar:
            with patch.object(Model, 'save'):
                tipo.save()
                tipo.nombre = 'Orientación vecinal'
                tipo.save()
        self.assertEqual(tipo.codigo, 'TAT-PRUEBA')
        generar.assert_called_once_with('TAT')


class SubatencionesUnitarias(SimpleTestCase):
    def test_subatencion_exige_tipo_padre(self):
        campo = SubAtencionForm().fields['tipo_atencion']
        with self.assertRaises(ValidationError) as error:
            campo.clean('')
        self.assertEqual(error.exception.code, 'required')

    def test_nombre_de_subatencion_no_puede_quedar_en_blanco(self):
        campo = SubAtencionForm().fields['nombre']
        self.assertEqual(campo.clean('Derivación comunitaria'), 'Derivación comunitaria')
        with self.assertRaises(ValidationError):
            campo.clean('   ')

    def test_codigo_y_etiqueta_de_subatencion_distinguen_su_tipo(self):
        padre = TipoAtencion(nombre='Orientación municipal')
        subatencion = SubAtencion(nombre='Derivación', tipo_atencion=padre)
        with patch('catalogosApp.models.generar_codigo', return_value='SAT-PRUEBA') as generar:
            with patch.object(Model, 'save'):
                subatencion.save()
                subatencion.save()
        self.assertEqual(str(subatencion), 'Derivación (Orientación municipal)')
        self.assertEqual(subatencion.codigo, 'SAT-PRUEBA')
        generar.assert_called_once_with('SAT')


class VecinosUnitarios(SimpleTestCase):
    def test_normaliza_movil_chileno_con_separadores(self):
        formulario = VecinoForm()
        formulario.cleaned_data = {'telefono': '+56 (9) 1234-5678'}
        self.assertEqual(formulario.clean_telefono(), '+56912345678')

    def test_rechaza_telefono_fijo_o_movil_incompleto(self):
        formulario = VecinoForm()
        for telefono in ('+56 2 1234 5678', '91234567'):
            with self.subTest(telefono=telefono), self.assertRaises(ValidationError):
                formulario.cleaned_data = {'telefono': telefono}
                formulario.clean_telefono()

    def test_rechaza_delegacion_distinta_de_la_fijada(self):
        delegacion = SimpleNamespace(pk=7)
        formulario = VecinoForm(delegacion_fija=delegacion, permitir_delegacion=False)
        formulario.cleaned_data = {'territorio': SimpleNamespace(pk=7)}
        self.assertIs(formulario.clean_territorio(), delegacion)
        formulario.cleaned_data = {'territorio': SimpleNamespace(pk=8)}
        with self.assertRaisesMessage(ValidationError, 'La delegación se asigna automáticamente'):
            formulario.clean_territorio()

    def test_rechaza_digito_verificador_incorrecto(self):
        formulario = VecinoForm()
        formulario.cleaned_data = {'rut': '12.345.678-0'}
        with self.assertRaisesMessage(ValidationError, 'el dígito verificador debe ser'):
            formulario.clean_rut()
