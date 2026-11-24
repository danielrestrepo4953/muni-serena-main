import io
import os
import unittest.mock as mock

from django.test import SimpleTestCase
from openpyxl import load_workbook

from .exportar import exportar_excel, sanear_celda
from .settings import _env_bool


class SanearCeldaTests(SimpleTestCase):
    def test_neutraliza_prefijos_de_formula(self):
        for peligroso in ('=cmd|/c calc', '+1+1', '-2+3', '@SUM(A1)', '\t=1', '\r=1'):
            with self.subTest(valor=peligroso):
                self.assertTrue(sanear_celda(peligroso).startswith("'"))

    def test_texto_normal_intacto(self):
        self.assertEqual(sanear_celda('Hola mundo'), 'Hola mundo')
        self.assertEqual(sanear_celda(''), '')

    def test_valores_no_texto_intactos(self):
        self.assertEqual(sanear_celda(42), 42)
        self.assertIsNone(sanear_celda(None))


class ExportarExcelTests(SimpleTestCase):
    def test_celda_peligrosa_se_exporta_como_texto(self):
        respuesta = exportar_excel('prueba.xlsx', 'Hoja', ['Encabezado'], [['=SUM(1,1)']])
        libro = load_workbook(io.BytesIO(respuesta.content))
        self.assertEqual(libro.active['A2'].value, "'=SUM(1,1)")

    def test_datos_normales_sin_alterar(self):
        respuesta = exportar_excel('prueba.xlsx', 'Hoja', ['Nombre'], [['Ana Rojas']])
        libro = load_workbook(io.BytesIO(respuesta.content))
        self.assertEqual(libro.active['A2'].value, 'Ana Rojas')


class EnvBoolTests(SimpleTestCase):
    def test_default_cuando_no_existe(self):
        self.assertTrue(_env_bool('SGR_VAR_INEXISTENTE', True))
        self.assertFalse(_env_bool('SGR_VAR_INEXISTENTE', False))

    def test_parsea_valores_verdaderos(self):
        with mock.patch.dict(os.environ, {'SGR_VAR_ON': 'ON'}):
            self.assertTrue(_env_bool('SGR_VAR_ON', False))

    def test_parsea_valores_falsos(self):
        with mock.patch.dict(os.environ, {'SGR_VAR_OFF': 'false'}):
            self.assertFalse(_env_bool('SGR_VAR_OFF', True))
