from django.core.management.base import BaseCommand

from rolCRUDApp.models import rol
from rolCRUDApp.permisos import MODULO_CLAVES, permisos_de_rol

ACCIONES = ('view', 'create', 'edit', 'delete')


class Command(BaseCommand):
    help = 'Muestra la matriz módulo x rol con sus permisos (verificación de coherencia).'

    def handle(self, *args, **options):
        roles = list(rol.objects.filter(estado=True).order_by('nombre'))
        permisos = {r.nombre: permisos_de_rol(r) for r in roles}

        self.stdout.write('Módulo'.ljust(18) + ' '.join(r.nombre[:12].ljust(12) for r in roles))
        for modulo in MODULO_CLAVES:
            celdas = []
            for r in roles:
                letras = ''.join(a[0].upper() if f'{modulo}.{a}' in permisos[r.nombre] else '.' for a in ACCIONES)
                celdas.append(letras.ljust(12))
            self.stdout.write(modulo.ljust(18) + ' '.join(celdas))
        self.stdout.write('Leyenda: V=Ver C=Crear E=Editar D=Eliminar  ·  .=sin permiso')
