from types import SimpleNamespace

from django.test import SimpleTestCase

from .services import color_semaforo


class SemaforoEsperadoTests(SimpleTestCase):
    def test_verde_ambar_rojo_contra_meta_esperada(self):
        periodo = SimpleNamespace(semaforo_verde=80, semaforo_ambar=60)
        self.assertEqual(color_semaforo(60, periodo, esperado_hoy=60), ('success', 'VERDE'))
        self.assertEqual(color_semaforo(50, periodo, esperado_hoy=60), ('warning', 'ÁMBAR'))
        self.assertEqual(color_semaforo(30, periodo, esperado_hoy=60), ('danger', 'ROJO'))

    def test_fallback_usa_umbrales_absolutos_del_periodo(self):
        periodo = SimpleNamespace(semaforo_verde=80, semaforo_ambar=60)
        self.assertEqual(color_semaforo(80, periodo), ('success', 'VERDE'))
        self.assertEqual(color_semaforo(60, periodo), ('warning', 'ÁMBAR'))
        self.assertEqual(color_semaforo(59, periodo), ('danger', 'ROJO'))
