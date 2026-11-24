from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from ficha_desempeno.models import Funcionario
from rolCRUDApp.models import UserRole

User = get_user_model()


class Command(BaseCommand):
    """Crea o enlaza una ficha de desempeño por cada cuenta de acceso.

    Deja las fichas personales alineadas con los usuarios reales del sistema:
    si ya existe una ficha sin cuenta con el mismo nombre, la enlaza; si no,
    crea la ficha. Es idempotente.
    """

    help = 'Alinea las fichas de desempeño con las cuentas de acceso existentes.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Muestra el resumen sin guardar cambios.')

    def handle(self, *args, **options):
        seco = options['dry_run']
        creadas = enlazadas = actualizadas = 0

        cuentas = User.objects.filter(is_superuser=False).order_by('username')
        for cuenta in cuentas:
            rol = (
                UserRole.objects.filter(user=cuenta, rol__estado=True)
                .select_related('rol')
                .first()
            )
            perfil = getattr(cuenta, 'security_profile', None)
            datos = {
                'nombre': cuenta.get_full_name() or cuenta.get_username(),
                'cargo': rol.rol.nombre if rol is not None else 'Funcionario',
                'delegacion': perfil.delegacion if perfil is not None else None,
            }

            funcionario = Funcionario.objects.filter(cuenta=cuenta).first()
            if funcionario is not None:
                if not seco:
                    Funcionario.objects.filter(pk=funcionario.pk).update(**datos)
                actualizadas += 1
                continue

            huerfana = Funcionario.objects.filter(
                cuenta__isnull=True, nombre__iexact=datos['nombre'],
            ).first()
            if huerfana is not None:
                if not seco:
                    Funcionario.objects.filter(pk=huerfana.pk).update(cuenta=cuenta, **datos)
                enlazadas += 1
                continue

            if not seco:
                Funcionario.objects.create(cuenta=cuenta, **datos)
            creadas += 1

        if seco:
            self.stdout.write(self.style.WARNING('Modo --dry-run: no se guardó ningún cambio.'))
        self.stdout.write(self.style.SUCCESS(
            f'Fichas creadas: {creadas} · enlazadas: {enlazadas} · actualizadas: {actualizadas}.'
        ))
