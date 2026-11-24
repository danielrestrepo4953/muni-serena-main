"""Completa cuenta y rol de funcionarios históricos sin acceso.

Crea cuentas inactivas (sin contraseña utilizable) para los funcionarios que
no tienen User y les asigna el rol correspondiente a su cargo. No crea accesos
abiertos: las cuentas quedan inactivas y con correo sin verificar.
"""

import unicodedata

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from ficha_desempeno.models import Funcionario
from loginApp.models import SecurityProfile
from rolCRUDApp.models import UserRole, rol

User = get_user_model()


class Command(BaseCommand):
    help = 'Vincula cuentas y roles faltantes a fichas de funcionarios.'

    def add_arguments(self, parser):
        parser.add_argument('--aplicar', action='store_true', help='Aplica los cambios.')

    def handle(self, *args, **options):
        aplicar = options['aplicar']
        sin_cuenta = Funcionario.objects.filter(cuenta__isnull=True)
        sin_rol = [
            f for f in Funcionario.objects.filter(cuenta__isnull=False)
            if not UserRole.objects.filter(user_id=f.cuenta_id, rol__estado=True).exists()
        ]
        self.stdout.write(f'Funcionarios sin cuenta: {sin_cuenta.count()}')
        self.stdout.write(f'Funcionarios con cuenta pero sin rol: {len(sin_rol)}')

        if not aplicar:
            self.stdout.write('Modo diagnóstico: usa --aplicar para corregir.')
            return

        creados = vinculados = roles_asignados = 0
        with transaction.atomic():
            for funcionario in sin_cuenta:
                cuenta = self._crear_cuenta(funcionario)
                Funcionario.objects.filter(pk=funcionario.pk).update(cuenta=cuenta)
                funcionario.cuenta = cuenta
                creados += 1
                if self._asignar_rol(funcionario, cuenta):
                    roles_asignados += 1
                vinculados += 1

            for funcionario in sin_rol:
                if self._asignar_rol(funcionario, funcionario.cuenta):
                    roles_asignados += 1
                vinculados += 1

        self.stdout.write(f'Cuentas creadas: {creados}')
        self.stdout.write(f'Funcionarios vinculados: {vinculados}')
        self.stdout.write(f'Roles asignados: {roles_asignados}')
        self.stdout.write(f'Funcionarios sin cuenta restantes: {Funcionario.objects.filter(cuenta__isnull=True).count()}')
        pendientes = [
            f for f in Funcionario.objects.filter(cuenta__isnull=False)
            if not UserRole.objects.filter(user_id=f.cuenta_id, rol__estado=True).exists()
        ]
        self.stdout.write(f'Funcionarios sin rol restantes: {len(pendientes)}')

    def _rol_para(self, funcionario):
        cargo = (
            funcionario.cargo_ref.nombre if funcionario.cargo_ref_id else funcionario.cargo or ''
        ).lower()
        objetivo = 'Funcionario'
        if 'alcalde' in cargo:
            objetivo = 'Alcalde'
        elif 'delegado' in cargo:
            objetivo = 'Delegado'
        elif 'coordinador' in cargo:
            objetivo = 'Coordinador'
        elif 'administrador' in cargo:
            objetivo = 'Administrador'
        return (
            rol.objects.filter(estado=True, nombre__iexact=objetivo).first()
            or rol.objects.filter(estado=True, nombre__iexact='Funcionario').first()
            or rol.objects.filter(estado=True).first()
        )

    def _asignar_rol(self, funcionario, cuenta):
        rol_objetivo = self._rol_para(funcionario)
        if rol_objetivo is None or cuenta is None:
            return False
        UserRole.objects.get_or_create(user=cuenta, rol=rol_objetivo)
        return True

    def _crear_cuenta(self, funcionario):
        base = self._normalizar(funcionario.nombre)[:24] or f'funcionario{funcionario.pk}'
        username = base
        contador = 0
        while User.objects.filter(username__iexact=username).exists():
            contador += 1
            username = f'{base}{contador}'
        nombre = (funcionario.nombre or '').strip().split()
        user = User(
            username=username,
            email=f'funcionario{funcionario.pk}@sgr.local',
            first_name=nombre[0][:150] if nombre else 'Funcionario',
            last_name=' '.join(nombre[1:])[:150] if len(nombre) > 1 else '',
            is_active=False,
        )
        user.set_unusable_password()
        user.save()
        perfil, _ = SecurityProfile.objects.get_or_create(user=user)
        perfil.correo_verificado = False
        perfil.delegacion = funcionario.delegacion
        perfil.save(update_fields=['correo_verificado', 'delegacion'])
        if funcionario.delegacion_id:
            perfil.delegaciones_autorizadas.set([funcionario.delegacion_id])
        return user

    def _normalizar(self, texto):
        base = unicodedata.normalize('NFKD', texto or '').encode('ascii', 'ignore').decode()
        return ''.join(ch for ch in base if ch.isalnum()).lower()
