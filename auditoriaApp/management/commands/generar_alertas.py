from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from agenda_colectiva.models import Compromiso
from auditoriaApp.models import Alerta
from evidenciasApp.models import Evidencia

User = get_user_model()


class Command(BaseCommand):
    help = 'Genera alertas por vencimientos de compromisos, evidencias pendientes y usuarios inactivos (RF-037).'

    def add_arguments(self, parser):
        parser.add_argument('--dias-inactividad', type=int, default=30)

    def handle(self, *args, **options):
        hoy = timezone.localdate()
        creadas = 0

        vencidos = Compromiso.objects.filter(fecha_compromiso__lt=hoy).exclude(
            estado=Compromiso.ESTADO_REALIZADO
        ).select_related('territorio')
        for compromiso in vencidos:
            _, nuevo = Alerta.objects.get_or_create(
                tipo=Alerta.TIPO_VENCIMIENTO,
                referencia=f'COMP-{compromiso.pk}',
                defaults={
                    'mensaje': f'El compromiso COMP-{compromiso.pk} venció el {compromiso.fecha_compromiso}.',
                    'severidad': 'alta',
                    'delegacion': compromiso.territorio,
                },
            )
            creadas += int(nuevo)

        pendientes = Evidencia.objects.filter(estado=Evidencia.ESTADO_PENDIENTE)
        for evidencia in pendientes:
            _, nuevo = Alerta.objects.get_or_create(
                tipo=Alerta.TIPO_EVIDENCIA,
                referencia=f'EVI-{evidencia.pk}',
                defaults={
                    'mensaje': f'Evidencia pendiente de revisión: {evidencia.titulo}.',
                    'severidad': 'media',
                    'delegacion': evidencia.delegacion,
                },
            )
            creadas += int(nuevo)

        limite = timezone.now() - timedelta(days=options['dias_inactividad'])
        inactivos = User.objects.filter(is_active=True).filter(
            Q(last_login__lt=limite) | Q(last_login__isnull=True)
        )
        for usuario in inactivos:
            _, nuevo = Alerta.objects.get_or_create(
                tipo=Alerta.TIPO_INACTIVIDAD,
                referencia=f'USR-{usuario.pk}',
                defaults={
                    'mensaje': f'El usuario {usuario.get_username()} no registra ingresos recientes.',
                    'severidad': 'info',
                },
            )
            creadas += int(nuevo)

        self.stdout.write(self.style.SUCCESS(f'Alertas generadas: {creadas} nuevas.'))
