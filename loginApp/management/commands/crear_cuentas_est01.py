import json
import os
import secrets
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from loginApp.models import SecurityProfile
from rolCRUDApp.models import UserRole, rol


class Command(BaseCommand):
    help = 'Crea 80 cuentas EST-01 verificadas y exporta credenciales privadas para k6.'

    def add_arguments(self, parser):
        parser.add_argument('--salida', required=True, type=Path)

    def handle(self, *args, **options):
        destino = options['salida']
        usuarios = get_user_model().objects
        nombres = [f'est01_{i:03d}' for i in range(1, 81)]
        correos = [f'{nombre}@example.invalid' for nombre in nombres]
        archivo_creado = False
        try:
            with transaction.atomic():
                roles = list(rol.objects.filter(nombre__iexact='Funcionario', estado=True))
                if len(roles) != 1:
                    raise CommandError('Se requiere exactamente un rol Funcionario activo.')
                if usuarios.filter(username__in=nombres).exists() or usuarios.filter(email__in=correos).exists():
                    raise CommandError('Ya hay cuentas del lote. Se canceló la creación.')
                fd = os.open(destino, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                archivo_creado = True
                with os.fdopen(fd, 'w', encoding='utf-8') as archivo:
                    cuentas = []
                    for nombre, correo in zip(nombres, correos):
                        clave = secrets.token_urlsafe(24)
                        usuario = usuarios.create_user(username=nombre, email=correo, password=clave)
                        SecurityProfile.objects.update_or_create(user=usuario, defaults={'correo_verificado': True})
                        UserRole.objects.create(user=usuario, rol=roles[0])
                        cuentas.append({'usuario': nombre, 'clave': clave, 'rol': roles[0].nombre})
                    json.dump(cuentas, archivo, ensure_ascii=False, indent=2)
                    archivo.flush()
                    os.fsync(archivo.fileno())
        except BaseException:
            if archivo_creado:
                destino.unlink(missing_ok=True)
            raise
        self.stdout.write(self.style.SUCCESS(f'80 cuentas creadas. Credenciales en {destino}'))
