from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

User = get_user_model()


class DemoAccountCommandTests(TestCase):
    @override_settings(DEBUG=False, DEV_MODE=False)
    def test_crear_cuentas_demo_bloqueado_fuera_de_desarrollo(self):
        with self.assertRaises(CommandError):
            call_command('crear_cuentas_demo', stdout=StringIO())

    def test_desactivar_cuentas_demo_solo_toca_sgr_local(self):
        demo = User.objects.create_user(
            username='funcionario',
            email='funcionario@sgr.local',
            password='Funcionario@2026!',
        )
        real = User.objects.create_user(
            username='funcionario_real',
            email='persona@municipalidad.cl',
            password='Clave@Segura2026',
        )

        call_command('desactivar_cuentas_demo', '--dry-run', stdout=StringIO())
        demo.refresh_from_db()
        self.assertTrue(demo.is_active)

        call_command('desactivar_cuentas_demo', stdout=StringIO())
        demo.refresh_from_db()
        real.refresh_from_db()
        self.assertFalse(demo.is_active)
        self.assertTrue(real.is_active)
