"""Crea cuentas locales de prueba para ver los paneles de inicio por rol.

Solo puede ejecutarse en desarrollo (DEBUG=True y DEV_MODE=True). Las
contraseñas ya no están hardcodeadas: se generan aleatoriamente o se toman de
`--password` / `SGR_DEMO_PASSWORD`, y se imprimen una sola vez.

    python manage.py crear_cuentas_demo
"""

import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from gestion_institucional.models import Delegacion
from loginApp.models import SecurityProfile
from loginApp.security import generar_password_temporal
from rolCRUDApp.models import UserRole, rol

User = get_user_model()

SUPERUSUARIOS = [
    {
        'username': 'superadmin',
        'email': 'superadmin@sgr.local',
        'first_name': 'Sofía',
        'last_name': 'Superadmin',
    },
    {
        'username': 'test',
        'email': 'test@sgr.local',
        'first_name': 'Test',
        'last_name': 'Pruebas',
    },
]

CUENTAS = [
    {
        'username': 'admin',
        'email': 'admin@sgr.local',
        'rol': 'Administrador',
        'first_name': 'Ada',
        'last_name': 'Administradora',
    },
    {
        'username': 'supervisor',
        'email': 'supervisor@sgr.local',
        'rol': 'Coordinador',
        'first_name': 'Sara',
        'last_name': 'Supervisora',
    },
    {
        'username': 'administrativo',
        'email': 'administrativo@sgr.local',
        'rol': 'Funcionario',
        'first_name': 'Ana',
        'last_name': 'Administrativa',
    },
    {
        'username': 'funcionario',
        'email': 'funcionario@sgr.local',
        'rol': 'Funcionario',
        'first_name': 'Fabián',
        'last_name': 'Funcionario',
    },
]


class Command(BaseCommand):
    help = 'Crea cuentas demo (una por perfil) y un superusuario solo para desarrollo local.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--solo-test',
            action='store_true',
            help='Crea/actualiza únicamente el superusuario "test".',
        )
        parser.add_argument(
            '--password',
            help=(
                'Contraseña común para todas las cuentas demo. Si se omite, se '
                'genera una contraseña aleatoria por cuenta.'
            ),
        )

    def handle(self, *args, **options):
        if not settings.DEBUG or not getattr(settings, 'DEV_MODE', False):
            raise CommandError(
                'crear_cuentas_demo solo puede ejecutarse en desarrollo '
                '(DEBUG=True y DEV_MODE=True). En producción usa '
                'desactivar_cuentas_demo.',
            )

        comun = options.get('password') or os.getenv('SGR_DEMO_PASSWORD')
        if comun:
            self.stdout.write(self.style.WARNING(
                'Usando una contraseña común para todas las cuentas demo. '
                'No reutilices esta clave fuera de desarrollo.',
            ))

        if options['solo_test']:
            usuario = next(u for u in SUPERUSUARIOS if u['username'] == 'test')
            password = comun or generar_password_temporal()
            self._crear_superusuario(usuario, None, password)
            self.stdout.write(self.style.SUCCESS(
                f'Usuario "{usuario["username"]}" listo (capacidad total).',
            ))
            self.stdout.write(f'Contraseña temporal: {password}')
            return

        if not rol.objects.exists():
            call_command('crear_roles_base')

        delegacion = Delegacion.objects.filter(activo=True).first()
        if delegacion is None:
            delegacion = Delegacion.objects.create(
                nombre='Delegación Demo Centro',
                encargado='Encargado Demo',
                direccion='Avenida Demo 123',
            )

        self.stdout.write(self.style.MIGRATE_HEADING('Cuentas demo (solo desarrollo)'))
        self.stdout.write(f'{"Usuario":<16}{"Perfil (rol)":<22}{"Contraseña"}')
        self.stdout.write('-' * 62)

        for cuenta in CUENTAS:
            rol_obj = rol.objects.filter(nombre=cuenta['rol'], estado=True).first()
            if rol_obj is None:
                self.stdout.write(self.style.WARNING(
                    f'  {cuenta["username"]}: no existe el rol "{cuenta["rol"]}"; se omite.',
                ))
                continue
            password = comun or generar_password_temporal()
            self._crear_cuenta(cuenta, rol_obj=rol_obj, delegacion=delegacion, password=password)
            self.stdout.write(f'{cuenta["username"]:<16}{cuenta["rol"]:<22}{password}')

        for datos in SUPERUSUARIOS:
            password = comun or generar_password_temporal()
            self._crear_superusuario(datos, delegacion, password)
            self.stdout.write(f'{datos["username"]:<16}{"Superusuario (todo)":<22}{password}')

        self.stdout.write(self.style.WARNING(
            '\nEstas credenciales son de desarrollo. No las compartas ni las uses en producción.',
        ))
        self.stdout.write(self.style.SUCCESS(
            'Listo. Ingresa en /login/ (el correo de cada cuenta ya está verificado).',
        ))

    def _crear_cuenta(self, cuenta, rol_obj, delegacion, password):
        user, _ = User.objects.get_or_create(username=cuenta['username'])
        user.email = cuenta['email']
        user.first_name = cuenta['first_name']
        user.last_name = cuenta['last_name']
        user.is_active = True
        user.set_password(password)
        user.save()

        UserRole.objects.filter(user=user).exclude(rol=rol_obj).delete()
        UserRole.objects.get_or_create(user=user, rol=rol_obj)

        perfil, _ = SecurityProfile.objects.get_or_create(user=user)
        perfil.correo_verificado = True
        perfil.activar_al_verificar = False
        perfil.debe_cambiar_contrasena = False
        perfil.recuperacion_en_curso = False
        perfil.bloqueado_hasta = None
        perfil.delegacion = delegacion
        perfil.save()
        perfil.delegaciones_autorizadas.set([delegacion.pk])
        return user

    def _crear_superusuario(self, datos, delegacion, password):
        user, _ = User.objects.get_or_create(username=datos['username'])
        user.email = datos['email']
        user.first_name = datos['first_name']
        user.last_name = datos['last_name']
        user.is_active = True
        user.is_staff = True
        user.is_superuser = True
        user.set_password(password)
        user.save()
        perfil, _ = SecurityProfile.objects.get_or_create(user=user)
        perfil.correo_verificado = True
        perfil.debe_cambiar_contrasena = False
        perfil.recuperacion_en_curso = False
        perfil.bloqueado_hasta = None
        if delegacion is not None:
            perfil.delegacion = delegacion
        perfil.save()
        return user
