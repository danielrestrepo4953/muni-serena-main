from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from gestion_institucional.delegados import actualizar_titular
from gestion_institucional.forms import DelegacionForm, delegados_disponibles
from gestion_institucional.models import Delegacion
from rolCRUDApp.models import UserRole, rol


class Command(BaseCommand):
    help = 'Revisa titulares de delegación y corrige casos inequívocos con --apply.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true')

    @transaction.atomic
    def handle(self, *args, **options):
        delegaciones = Delegacion.objects.order_by('pk')
        if options['apply']:
            delegaciones = delegaciones.select_for_update()
        bajas = []
        for delegacion in delegaciones:
            candidatos = list(delegados_disponibles().filter(
                security_profile__delegacion=delegacion,
            ))
            titular = delegacion.delegado_id
            ids = {cuenta.pk for cuenta in candidatos}
            if titular and titular not in ids:
                self.stdout.write(f'Revisión manual: delegación {delegacion.pk}, titular {titular}, cuentas {sorted(ids)}.')
                continue
            if not titular and len(candidatos) > 1:
                self.stdout.write(f'Revisión manual: delegación {delegacion.pk}, cuentas {sorted(ids)}.')
                continue
            if not titular and candidatos:
                cuenta = candidatos[0]
                if cuenta.delegaciones_a_cargo.exists():
                    self.stdout.write(f'Revisión manual: delegación {delegacion.pk}, cuenta {cuenta.pk} ya nombrada en otro territorio.')
                    continue
                self.stdout.write(f'Asignación oficial: delegación {delegacion.pk}, cuenta {cuenta.pk}.')
                if options['apply']:
                    actualizar_titular(cuenta, delegacion)
            elif titular:
                for cuenta in candidatos:
                    if cuenta.pk != titular:
                        if cuenta.delegaciones_a_cargo.exists():
                            self.stdout.write(f'Revisión manual: cuenta {cuenta.pk} también es titular en otro territorio.')
                        else:
                            bajas.append(cuenta.pk)
                            self.stdout.write(f'Convertir a Funcionario: delegación {delegacion.pk}, cuenta {cuenta.pk}.')
        if options['apply'] and bajas:
            funcionario = rol.objects.filter(nombre__iexact='Funcionario', estado=True).order_by('pk').first()
            if funcionario is None:
                raise CommandError('Se requiere un rol Funcionario activo para aplicar las correcciones.')
            for cuenta_id in bajas:
                UserRole.objects.filter(user_id=cuenta_id).exclude(rol=funcionario).delete()
                UserRole.objects.get_or_create(user_id=cuenta_id, rol=funcionario)
                DelegacionForm._sincronizar_ficha(cuenta_id, funcionario.nombre)
        if not options['apply']:
            self.stdout.write('Vista previa. Usa --apply para guardar los casos inequívocos.')
