"""Desactiva las cuentas demo conocidas del SGR.

Pensado para ejecutarse en producción después de un despliegue o como parte de
la respuesta a un incidente. Solo toca cuentas con correo @sgr.local para no
desactivar por error a una persona real que use el mismo nombre de usuario.

    python manage.py desactivar_cuentas_demo --dry-run
    python manage.py desactivar_cuentas_demo
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

User = get_user_model()

CUENTAS_DEMO = (
    'superadmin',
    'test',
    'admin',
    'supervisor',
    'administrativo',
    'funcionario',
)


class Command(BaseCommand):
    help = 'Desactiva las cuentas demo hardcodeadas del proyecto (solo correos @sgr.local).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Muestra las cuentas que se desactivarían sin modificar la base de datos.',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        cuentas = User.objects.filter(
            username__in=CUENTAS_DEMO,
            email__iendswith='@sgr.local',
        ).order_by('username')

        if not cuentas.exists():
            self.stdout.write(self.style.SUCCESS(
                'No se encontraron cuentas demo @sgr.local activas.',
            ))
            return

        for user in cuentas:
            if dry_run:
                self.stdout.write(
                    f'[dry-run] Se desactivaría: {user.get_username()} <{user.email}>',
                )
                continue
            user.is_active = False
            user.save(update_fields=['is_active'])
            self.stdout.write(self.style.WARNING(
                f'Cuenta desactivada: {user.get_username()} <{user.email}>',
            ))

        if dry_run:
            self.stdout.write('Ejecuta sin --dry-run para aplicar los cambios.')
        else:
            self.stdout.write(self.style.SUCCESS(
                'Cuentas demo desactivadas. Revisa RegistroAuditoria y las sesiones activas.',
            ))
