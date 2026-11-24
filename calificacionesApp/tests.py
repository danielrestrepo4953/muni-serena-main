from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from rolCRUDApp.models import UserRole, permiso, rol

from .models import CalificacionTributaria
from .services import aplicar_fila, parse_csv


def _factores(valor):
    return {str(i): valor for i in range(8, 38)}


class FactorValidationTests(TestCase):
    def _calificacion(self, factores):
        return CalificacionTributaria(
            ejercicio=2026,
            mercado=CalificacionTributaria.MERCADO_ACCIONES,
            instrumento='Copec',
            secuencia_evento='10001',
            factores=factores,
        )

    def test_acepta_suma_factores_hasta_uno(self):
        registro = self._calificacion(_factores('0.10'))
        registro.full_clean()

    def test_rechaza_suma_factores_mayor_a_uno(self):
        with self.assertRaises(ValidationError):
            self._calificacion(_factores('0.20')).full_clean()

    def test_calcula_factores_desde_montos(self):
        registro = self._calificacion({})
        registro.montos = {str(i): '100' for i in range(8, 38)}
        registro.calcular_factores()
        self.assertAlmostEqual(float(registro.factores['8']), 100 / 1200, places=6)


class CsvParseTests(TestCase):
    def test_previsualiza_y_marca_invalidas(self):
        contenido = (
            'Ejercicio,Mercado,Instrumento,Secuencia,Factor 8,Factor 9\n'
            '2026,Acciones,Copec,10001,0.4,0.3\n'
            '2026,Acciones,Enel,10002,0.9,0.9\n'
        )
        filas, errores = parse_csv(contenido)
        self.assertEqual(errores, [])
        self.assertTrue(filas[0]['valida'])
        self.assertFalse(filas[1]['valida'])
        self.assertIn('supera 1', ' '.join(filas[1]['errores']))

    def test_aplicar_fila_crea_y_actualiza(self):
        fila = {
            'ejercicio': 2026, 'mercado': 'Acciones', 'instrumento': 'Copec',
            'secuencia_evento': '10001', 'dividendo': '' ,
            **{f'factor_{i}': '0.05' for i in range(8, 38)},
        }
        _, creado = aplicar_fila(fila, None)
        self.assertTrue(creado)
        _, creado = aplicar_fila(fila, None)
        self.assertFalse(creado)
        self.assertEqual(CalificacionTributaria.objects.count(), 1)


class CalificacionViewsTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='tributario', email='tributario@example.org', password='Municipal@2026Segura',
        )
        profile = self.user.security_profile
        profile.correo_verificado = True
        profile.save(update_fields=['correo_verificado'])
        cargo = rol.objects.create(nombre='Tributario', descripcion='Calificaciones')
        cargo.permisos.add(*permiso.objects.filter(codigo__in=[
            'calificaciones.view', 'calificaciones.create',
        ]))
        UserRole.objects.create(user=self.user, rol=cargo)
        self.client.force_login(self.user)

    def test_lista_responde(self):
        respuesta = self.client.get('/calificaciones/')
        self.assertEqual(respuesta.status_code, 200)

    def test_crear_calificacion_en_modal(self):
        respuesta = self.client.get('/calificaciones/crear/', HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'data-modal-form')
