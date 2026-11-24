from collections import defaultdict

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from vecinosApp.models import JuntaVecinal, MiembroDirectiva, Vecino


CARGOS_MIRROREADOS = (
    ('presidente_vecino', MiembroDirectiva.PRESIDENTE),
    ('secretario', MiembroDirectiva.SECRETARIO),
    ('tesorero', MiembroDirectiva.TESORERO),
)


class Command(BaseCommand):
    help = 'Revisa o concilia cargos de directiva y afiliaciones de vecinos.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--apply',
            action='store_true',
            help='Aplica los cambios seguros identificados; por defecto solo informa.',
        )

    def handle(self, *args, **options):
        aplicar = options['apply']
        juntas = list(JuntaVecinal.objects.order_by('pk'))
        esperados = {}
        cargos_por_vecino = defaultdict(list)

        for junta in juntas:
            for campo, cargo in CARGOS_MIRROREADOS:
                vecino_id = getattr(junta, f'{campo}_id') if junta.activa else None
                esperados[(junta.pk, cargo)] = vecino_id
                if vecino_id:
                    cargos_por_vecino[(vecino_id, cargo)].append(junta.pk)

        directores = list(
            MiembroDirectiva.objects.filter(
                cargo=MiembroDirectiva.DIRECTOR,
                activo=True,
                junta__activa=True,
            ).values_list('pk', 'junta_id', 'vecino_id')
        )
        for miembro_id, junta_id, vecino_id in directores:
            cargos_por_vecino[(vecino_id, MiembroDirectiva.DIRECTOR)].append(junta_id)

        conflictos = {
            clave: juntas_ids
            for clave, juntas_ids in cargos_por_vecino.items()
            if len(set(juntas_ids)) > 1
        }
        if conflictos:
            for (vecino_id, cargo), juntas_ids in sorted(conflictos.items()):
                self.stderr.write(
                    f'Conflicto: vecino {vecino_id} tiene cargo {cargo} '
                    f'en juntas {", ".join(map(str, sorted(set(juntas_ids))))}.'
                )
            if aplicar:
                raise CommandError(
                    'No se aplicaron cambios: resuelve los cargos duplicados y vuelve a ejecutar.'
                )

        cambios = []
        for (junta_id, cargo), vecino_id in esperados.items():
            miembros = list(
                MiembroDirectiva.objects.filter(junta_id=junta_id, cargo=cargo).order_by('pk')
            )
            activos_objetivo = [
                miembro for miembro in miembros
                if vecino_id and miembro.vecino_id == vecino_id and miembro.activo
            ]
            if vecino_id is None:
                cambios.extend(
                    ('desactivar', miembro)
                    for miembro in miembros if miembro.activo
                )
            elif activos_objetivo:
                cambios.extend(
                    ('desactivar', miembro)
                    for miembro in miembros
                    if miembro.activo and miembro.vecino_id != vecino_id
                )
            else:
                candidato = next(
                    (miembro for miembro in miembros if miembro.vecino_id == vecino_id),
                    miembros[0] if miembros else None,
                )
                cambios.extend(
                    ('desactivar', miembro)
                    for miembro in miembros
                    if miembro.activo and miembro is not candidato
                )
                cambios.append(('activar' if candidato else 'crear', (candidato, junta_id, cargo, vecino_id)))

        cambios.extend(
            ('desactivar', miembro)
            for miembro in MiembroDirectiva.objects.filter(
                junta__activa=False,
                cargo=MiembroDirectiva.DIRECTOR,
                activo=True,
            ).order_by('pk')
        )

        vecinos_con_cargo = {
            vecino_id for vecino_id, _cargo in cargos_por_vecino
        }
        afiliaciones = list(
            Vecino.objects.filter(
                junta_vecinal__isnull=False,
                pk__in=vecinos_con_cargo,
            ).values_list('pk', 'junta_vecinal_id')
        )

        self.stdout.write(
            f'Cargos a revisar: {len(cambios)}; afiliaciones de vecino a limpiar: {len(afiliaciones)}.'
        )
        for accion, dato in cambios:
            if accion == 'desactivar':
                self.stdout.write(
                    f'Desactivar cargo {dato.cargo} de vecino {dato.vecino_id} en junta {dato.junta_id}.'
                )
            else:
                miembro, junta_id, cargo, vecino_id = dato
                verbo = 'Activar' if accion == 'activar' else 'Crear'
                self.stdout.write(
                    f'{verbo} cargo {cargo} de vecino {vecino_id} en junta {junta_id}.'
                )
        for vecino_id, junta_id in afiliaciones:
            self.stdout.write(
                f'Limpiar afiliación de vecino {vecino_id} a junta {junta_id}: tiene cargo activo.'
            )

        if not aplicar:
            self.stdout.write(self.style.WARNING('Vista previa solamente; no se modificaron datos.'))
            return

        with transaction.atomic():
            for accion, dato in cambios:
                if accion == 'desactivar':
                    MiembroDirectiva.objects.filter(pk=dato.pk).update(activo=False)
                    continue
                miembro, junta_id, cargo, vecino_id = dato
                if miembro is None:
                    MiembroDirectiva.objects.create(
                        junta_id=junta_id,
                        cargo=cargo,
                        vecino_id=vecino_id,
                        activo=True,
                    )
                else:
                    MiembroDirectiva.objects.filter(pk=miembro.pk).update(
                        vecino_id=vecino_id,
                        activo=True,
                    )
            Vecino.objects.filter(pk__in=[vecino_id for vecino_id, _ in afiliaciones]).update(
                junta_vecinal=None,
            )

        self.stdout.write(self.style.SUCCESS('Conciliación aplicada correctamente.'))
