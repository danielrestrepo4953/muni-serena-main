from django.test import TestCase

from catalogosApp.models import Cargo
from gestion_institucional.models import Delegacion

from .forms import FuncionarioForm


class FuncionarioCargoCatalogoTests(TestCase):
    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Cargo Test', encargado='Encargado',
            direccion='Calle 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.cargo = Cargo.objects.create(nombre='Profesional')

    def test_formulario_usa_cargo_del_catalogo(self):
        form = FuncionarioForm(data={
            'nombre': 'Ana Profesional',
            'cargo_ref': self.cargo.pk,
            'delegacion': self.delegacion.pk,
            'meta_trimestre': 8,
        })
        self.assertTrue(form.is_valid(), form.errors)
        funcionario = form.save()
        self.assertEqual(funcionario.cargo_ref, self.cargo)
        self.assertEqual(funcionario.cargo, 'Profesional')
