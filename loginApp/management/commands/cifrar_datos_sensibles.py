from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from agenda_colectiva.models import Compromiso
from atencion_social.models import AtencionCaso, CasoSocial
from usuariosCRUDApp.models import usuario
from vecinosApp.models import Vecino


class Command(BaseCommand):
    help = 'Cifra los datos sensibles existentes (reversible) y recalcula los indices ciegos.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--force',
            action='store_true',
            help='Ejecutar aunque DEV_MODE sea False.',
        )

    def handle(self, *args, **options):
        if not settings.DEV_MODE and not options.get('force'):
            raise CommandError(
                'Este comando reescribe todos los registros sensibles. Usa --force en producción.'
            )
        total = 0
        for caso in CasoSocial.objects.all():
            caso.save()
            total += 1
        for atencion in AtencionCaso.objects.all():
            atencion.save()
            total += 1
        for compromiso in Compromiso.objects.all():
            compromiso.save()
            total += 1
        for perfil in usuario.objects.all():
            perfil.save()
            total += 1
        for vecino in Vecino.objects.all():
            vecino.save()
            total += 1
        self.stdout.write(self.style.SUCCESS(f'Registros cifrados/actualizados: {total}'))
