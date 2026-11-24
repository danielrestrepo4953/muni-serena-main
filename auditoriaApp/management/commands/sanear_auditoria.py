"""Enmascara PII en los registros de auditoría existentes.

Los registros nuevos ya se guardan enmascarados por `auditoriaApp/signals.py`.
Este comando limpia el histórico que pudo quedar con RUT, teléfono, dirección,
correo u observaciones en texto plano.

    python manage.py sanear_auditoria --dry-run
    python manage.py sanear_auditoria
"""

import re

from django.core.management.base import BaseCommand

from auditoriaApp.models import RegistroAuditoria

CAMPOS_SENSIBLES = (
    'rut',
    'rut_hash',
    'direccion',
    'telefono',
    'fono_contacto',
    'email',
    'observacion',
    'observaciones',
    'contacto',
    'first_name',
    'last_name',
    'nombre_vecino',
)

_PATRON = re.compile(
    r'\b(' + '|'.join(re.escape(campo) for campo in CAMPOS_SENSIBLES) + r')=[^;]*',
    re.IGNORECASE,
)


def sanear_texto(texto):
    if not texto:
        return texto
    return _PATRON.sub(lambda coincidencia: f'{coincidencia.group(1)}="***"', texto)


class Command(BaseCommand):
    help = 'Enmascara PII en valor_antiguo/valor_nuevo de los registros de auditoría.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Cuenta los registros que se modificarían sin guardar cambios.',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        cambios = 0

        for registro in RegistroAuditoria.objects.only(
            'id', 'valor_antiguo', 'valor_nuevo',
        ).iterator():
            antiguo = sanear_texto(registro.valor_antiguo)
            nuevo = sanear_texto(registro.valor_nuevo)
            if antiguo == registro.valor_antiguo and nuevo == registro.valor_nuevo:
                continue

            cambios += 1
            if not dry_run:
                RegistroAuditoria.objects.filter(pk=registro.pk).update(
                    valor_antiguo=antiguo,
                    valor_nuevo=nuevo,
                )

        if dry_run:
            self.stdout.write(
                f'[dry-run] Se sanearían {cambios} registros de auditoría.',
            )
        else:
            self.stdout.write(self.style.SUCCESS(
                f'Registros de auditoría saneados: {cambios}.',
            ))
