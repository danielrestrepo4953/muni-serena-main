"""Consolida las actividades legacy en ActividadesApp.

ActividadesApp es la implementación con evidencias, verificación, auditoría y
control de avance. Este comando copia cada fila de ficha_desempeno.Actividad,
la vincula a su compromiso cuando existe y elimina la fila legacy. Es
idempotente mediante legacy_id.
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from agenda_colectiva.models import Compromiso
from catalogosApp.models import Cargo
from configurarMetasApp.models import ItemMeta, Periodo, periodo_vigente
from ficha_desempeno.models import Actividad as ActividadLegacy
from ficha_desempeno.models import Funcionario, ItemDesempeno
from gestion_institucional.models import Delegacion
from ActividadesApp.models import Actividad as ActividadNueva

User = get_user_model()


class Command(BaseCommand):
    help = 'Copia actividades legacy a ActividadesApp y elimina las filas legacy.'

    def add_arguments(self, parser):
        parser.add_argument('--aplicar', action='store_true', help='Copia y elimina en una transacción.')

    def handle(self, *args, **options):
        aplicar = options['aplicar']
        total = ActividadLegacy.objects.count()
        self.stdout.write(f'Actividades legacy: {total}')
        self.stdout.write(f'Actividades nuevas antes: {ActividadNueva.objects.count()}')

        copiadas = 0
        existentes = 0
        for legacy in ActividadLegacy.objects.select_related(
            'cuenta', 'funcionario__cuenta', 'funcionario__delegacion', 'item', 'delegacion',
        ).iterator():
            if ActividadNueva.objects.filter(legacy_id=legacy.pk).exists():
                existentes += 1
                continue
            if aplicar:
                with transaction.atomic():
                    self._copiar(legacy)
                copiadas += 1
            else:
                copiadas += 1

        if aplicar:
            eliminadas, _ = ActividadLegacy.objects.all().delete()
            self.stdout.write(f'Filas legacy eliminadas: {eliminadas}')
        else:
            self.stdout.write('Modo diagnóstico: usa --aplicar para copiar y eliminar.')

        self.stdout.write(f'Actividades nuevas después: {ActividadNueva.objects.count()}')
        self.stdout.write(f'Copiadas: {copiadas}; ya existentes: {existentes}')

    def _copiar(self, legacy):
        funcionario = legacy.funcionario
        cuenta = legacy.cuenta or (funcionario.cuenta if funcionario else None)

        if funcionario is None and cuenta is not None:
            funcionario = Funcionario.objects.filter(cuenta=cuenta).first()

        if cuenta is None and funcionario is not None:
            cuenta = funcionario.cuenta

        if cuenta is None:
            cuenta = self._usuario_regularizacion()

        if funcionario is None:
            funcionario = self._funcionario_regularizacion(
                cuenta, legacy.delegacion or self._delegacion_regularizacion(),
            )

        item = legacy.item or self._item_regularizacion(funcionario)
        compromiso = (
            Compromiso.objects.filter(actividad_id=legacy.pk)
            .select_related('territorio')
            .first()
        )
        contacto = (compromiso.vecino if compromiso else funcionario.nombre)[:120]
        telefono = compromiso.telefono if compromiso else ''
        estado = {
            'Validada': ActividadNueva.ESTADO_APROBADA,
            'Rechazada': ActividadNueva.ESTADO_RECHAZADA,
            'Completada': ActividadNueva.ESTADO_PENDIENTE,
            'Registrada': ActividadNueva.ESTADO_PENDIENTE,
        }.get(legacy.estado, ActividadNueva.ESTADO_PENDIENTE)

        nueva = ActividadNueva.objects.create(
            legacy_id=legacy.pk,
            cuenta=cuenta,
            funcionario=funcionario,
            fecha=legacy.fecha,
            descripcion=legacy.descripcion,
            contacto=contacto,
            telefono=telefono,
            item=item,
            cantidad=legacy.cantidad or 1,
            compromiso=compromiso,
            estado=estado,
            avance_aplicado=bool(legacy.avance_aplicado or legacy.estado == 'Validada'),
            aplicado_en=legacy.aplicado_en,
            observacion_verificacion=f'Migrada desde actividad legacy #{legacy.pk}.',
        )
        ActividadNueva.objects.filter(pk=nueva.pk).update(creado_en=legacy.creado_en)

    def _usuario_regularizacion(self):
        user, created = User.objects.get_or_create(
            username='regularizacion_sgr',
            defaults={
                'email': 'regularizacion@sgr.local',
                'first_name': 'Regularización',
                'last_name': 'SGR',
                'is_active': False,
            },
        )
        if created:
            user.set_unusable_password()
            user.save(update_fields=['password'])
        return user

    def _delegacion_regularizacion(self):
        delegacion, _ = Delegacion.objects.get_or_create(
            nombre='Regularización / Sin territorio',
            defaults={
                'encargado': 'Regularización',
                'direccion': 'Sin dirección registrada',
                'tipo': Delegacion.TIPO_URBANA,
                'activo': False,
            },
        )
        return delegacion

    def _funcionario_regularizacion(self, cuenta, delegacion):
        cargo, _ = Cargo.objects.get_or_create(nombre='Regularización')
        funcionario, _ = Funcionario.objects.get_or_create(
            cuenta=cuenta,
            defaults={
                'nombre': cuenta.get_full_name() or cuenta.get_username(),
                'cargo': 'Regularización',
                'cargo_ref': cargo,
                'delegacion': delegacion,
            },
        )
        return funcionario

    def _item_regularizacion(self, funcionario):
        periodo = periodo_vigente() or Periodo.objects.first()
        if periodo is None:
            periodo = Periodo.objects.create(nombre='Regularización', estado=Periodo.ESTADO_INACTIVO)
        item_meta, _ = ItemMeta.objects.get_or_create(
            periodo=periodo,
            nombre='Actividad migrada sin ítem',
            defaults={
                'descripcion': 'Ítem de regularización para actividades legacy sin ítem.',
                'meta': 1,
                'ponderacion': 0,
                'estado': False,
            },
        )
        item, _ = ItemDesempeno.objects.get_or_create(
            funcionario=funcionario,
            nombre='Actividad migrada sin ítem',
            defaults={
                'item_meta': item_meta,
                'meta': 1,
                'avance': 0,
                'ponderador': 0,
            },
        )
        return item
