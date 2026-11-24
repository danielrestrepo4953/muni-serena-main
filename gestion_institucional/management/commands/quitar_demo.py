"""Quita la palabra "demo" de los datos sembrados por poblar_datos_demo.

Renombra los registros existentes (nombres, títulos, direcciones y correos) sin
tocar el resto del contenido. Es idempotente: volver a ejecutarlo no cambia nada.

    python manage.py quitar_demo
    python manage.py quitar_demo --dry-run
"""

import re

from django.core.management.base import BaseCommand
from django.db import transaction

from atencion_social.models import CasoSocial
from atencionCiudadanaApp.models import AtencionCiudadana
from agenda_colectiva.models import Compromiso
from catalogosApp.models import SubAtencion, TipoAtencion
from configurarMetasApp.models import ItemMeta, Periodo
from evidenciasApp.models import Evidencia
from ficha_desempeno.models import Funcionario, ItemDesempeno
from usuariosCRUDApp.models import usuario
from vecinosApp.models import Vecino

PATRON = re.compile(r'\bdemo\b[\.\s]*', re.IGNORECASE)

OBJETIVOS = [
    (TipoAtencion, ['nombre']),
    (SubAtencion, ['nombre']),
    (Periodo, ['nombre']),
    (ItemMeta, ['nombre']),
    (usuario, ['correo']),
    (Funcionario, ['nombre']),
    (ItemDesempeno, ['nombre']),
    (Vecino, ['nombre', 'direccion']),
    (CasoSocial, ['nombre_vecino', 'direccion']),
    (Compromiso, ['vecino']),
    (Evidencia, ['titulo']),
    (AtencionCiudadana, ['solicitante']),
]


class Command(BaseCommand):
    help = 'Quita la palabra "demo" de los datos ya creados (nombres, títulos, direcciones y correos).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run', action='store_true',
            help='Muestra cuántos registros cambiarían sin guardar nada.',
        )

    def handle(self, *args, **options):
        simular = options['dry_run']
        total = 0

        with transaction.atomic():
            for modelo, campos in OBJETIVOS:
                cambios = []
                for registro in modelo.objects.all():
                    actualizado = False
                    for campo in campos:
                        actual = getattr(registro, campo) or ''
                        limpio = self._limpiar(actual)
                        if limpio != actual:
                            setattr(registro, campo, limpio)
                            actualizado = True
                    if actualizado:
                        cambios.append(registro)
                if not simular:
                    for registro in cambios:
                        registro.save()
                total += len(cambios)
                if cambios:
                    self.stdout.write(f'{modelo.__name__}: {len(cambios)} registros')

        if simular:
            self.stdout.write(self.style.WARNING(f'Simulación: {total} registros cambiarían.'))
        else:
            self.stdout.write(self.style.SUCCESS(f'{total} registros actualizados.'))

    @staticmethod
    def _limpiar(valor):
        limpio = PATRON.sub('', valor).strip()
        return limpio or valor
