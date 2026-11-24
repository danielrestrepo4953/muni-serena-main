from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from gestion_institucional.models import Delegacion
from vecinosApp.models import Vecino


class NormalizarNombresTests(TestCase):
    def test_quita_numeros_de_nombres_historicos(self):
        delegacion = Delegacion.objects.create(
            nombre='Delegación Nombres', encargado='Ana Nombres',
            direccion='Calle 1', tipo=Delegacion.TIPO_URBANA,
        )
        vecino = Vecino.objects.create(
            nombre='Amanda Flores 0162', rut='12.345.678-5',
            direccion='Calle 2', telefono='+56911112222',
            territorio=delegacion,
        )

        call_command('normalizar_nombres', '--apply', stdout=StringIO())

        vecino.refresh_from_db()
        self.assertEqual(vecino.nombre, 'Amanda Flores')
