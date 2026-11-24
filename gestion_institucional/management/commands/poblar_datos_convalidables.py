"""Carga datos convalidables y coherentes para la evaluación del SGR.

El comando es idempotente por claves naturales y está pensado para ejecutarse
después de un respaldo. Sin ``--apply`` solo muestra el plan.

    python manage.py poblar_datos_convalidables
    python manage.py poblar_datos_convalidables --apply --force-prod
"""

import secrets
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from agenda_colectiva.models import Compromiso, CompromisoAvance
from atencion_social.models import CasoSocial
from calendarioApp.models import Trimestre
from configurarMetasApp.models import ItemMeta, Periodo
from ficha_desempeno.models import Funcionario
from gestion_institucional.models import Delegacion
from gestorPeriodosApp.models import InstanciaProgramacion, ProgramacionPeriodo
from gestorPeriodosApp.services import sincronizar_items_programacion
from loginApp.models import SecurityProfile
from rolCRUDApp.models import UserRole, rol
from vecinosApp.models import JuntaVecinal, Vecino

User = get_user_model()

DELEGACIONES_REALES = [
    'Las Compañías', 'La Pampa', 'La Antena - La Florida',
    'Avenida del Mar', 'Centro', 'Rural',
]
ITEMS_BASE = [
    ('Cumplimiento de compromisos', 20),
    ('Ejecución de actividades planificadas', 20),
    ('Reuniones con juntas de vecinos', 20),
    ('Ingreso de cartas al tubo', 20),
    ('Tareas administrativas', 20),
]
CUENTAS = [
    ('cvlalcalde', 'Alcalde', 'Alcalde', None),
    ('cvladministrador', 'Administrador', 'Administrador', None),
    ('cvlcoordinador', 'Coordinador', 'Coordinador', 'Centro'),
    ('cvldelegado', 'Delegado', 'Delegado', 'Centro'),
    ('cvlfuncionario', 'Funcionario', 'Funcionario', 'Centro'),
    ('cvlverificador', 'Verificador', 'Verificador', 'Centro'),
]


class Command(BaseCommand):
    help = 'Carga períodos, trimestres, juntas, vecinos y cuentas coherentes para evaluar el SGR.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Aplica los cambios.')
        parser.add_argument(
            '--force-prod', action='store_true',
            help='Obligatorio cuando DEV_MODE=False (producción).',
        )
        parser.add_argument('--lote', default='CVL-2026', help='Nombre del lote de datos.')

    def handle(self, *args, **options):
        if not settings.DEV_MODE and not options['force_prod']:
            raise CommandError(
                'Producción detectada. Ejecuta con --force-prod después de un respaldo.'
            )
        self.stdout.write(f'Base de datos: {settings.DATABASES["default"]["NAME"]}')
        self.stdout.write(f'DEV_MODE={settings.DEV_MODE} · lote {options["lote"]}')

        if not options['apply']:
            self.stdout.write(self.style.WARNING(
                'Vista previa: no se escribió nada. Usa --apply para cargar los datos.'
            ))
            self._resumen()
            return

        with transaction.atomic():
            periodo = self._periodo()
            self._programaciones(periodo)
            self._trimestres()
            self._juntas()
            self._casos()
            self._compromisos()
            self._cuentas()
        self._verificar()
        self._resumen()
        self.stdout.write(self.style.SUCCESS('Datos convalidables cargados correctamente.'))

    # ------------------------------------------------------------------ pasos
    def _periodo(self):
        periodo, creado = Periodo.objects.get_or_create(
            nombre='Gestión 2026',
            defaults={
                'fecha_inicio': date(2026, 1, 1),
                'fecha_fin': date(2026, 12, 31),
                'estado': Periodo.ESTADO_ACTIVO,
                'umbral_minimo_cumplimiento': Decimal('80'),
                'maximo_computable': Decimal('150'),
                'semaforo_verde': Decimal('80'),
                'semaforo_ambar': Decimal('60'),
            },
        )
        delegaciones = Delegacion.objects.filter(nombre__in=DELEGACIONES_REALES)
        periodo.delegaciones.set(delegaciones)
        if creado:
            self.stdout.write(f'  Período creado: {periodo.nombre}')
        for nombre, ponderacion in ITEMS_BASE:
            ItemMeta.objects.get_or_create(
                periodo=periodo,
                nombre=nombre,
                defaults={
                    'descripcion': 'Ítem base del período de evaluación.',
                    'meta': Decimal('1'),
                    'ponderacion': Decimal(ponderacion),
                    'estado': True,
                },
            )
        return periodo

    def _programaciones(self, periodo):
        delegaciones = Delegacion.objects.filter(nombre__in=DELEGACIONES_REALES)
        hoy = timezone.localdate()
        instancias = InstanciaProgramacion.objects.filter(periodo=periodo)
        numero = (instancias.order_by('-numero').values_list('numero', flat=True).first() or 0) + 1
        instancia = instancias.filter(numero=numero - 1).first()
        if instancia is None:
            instancia = InstanciaProgramacion.objects.create(
                periodo=periodo, numero=numero, creado_por=None,
            )
        creadas = 0
        for orden, delegacion in enumerate(delegaciones.order_by('nombre'), start=1):
            programacion, creada = ProgramacionPeriodo.objects.get_or_create(
                instancia=instancia,
                delegacion=delegacion,
                defaults={
                    'periodo': periodo,
                    'fecha_inicio': date(2026, 1, 1),
                    'fecha_fin': date(2026, 12, 31),
                    'orden': orden,
                    'estado': ProgramacionPeriodo.ESTADO_ACTIVO,
                    'inicio_real': hoy,
                },
            )
            if not creada and programacion.estado != ProgramacionPeriodo.ESTADO_ACTIVO:
                programacion.estado = ProgramacionPeriodo.ESTADO_ACTIVO
                programacion.inicio_real = hoy
                programacion.save(update_fields=['estado', 'inicio_real'])
            creadas += int(creada)
            try:
                sincronizar_items_programacion(programacion, normalizar_ponderadores=True)
            except Exception as error:  # pragma: no cover - depende de datos existentes
                self.stdout.write(self.style.WARNING(
                    f'  Aviso al sincronizar ítems de {delegacion.nombre}: {error}'
                ))
        self.stdout.write(f'  Programaciones creadas: {creadas} · instancia {instancia.numero}')

    def _trimestres(self):
        hoy = timezone.localdate()
        Trimestre.objects.update(activo=False)
        for numero in range(1, 5):
            inicio = date(2026, 3 * numero - 2, 1)
            if numero == 4:
                fin = date(2026, 12, 31)
            else:
                siguiente = date(2026, 3 * numero + 1, 1)
                fin = date.fromordinal(siguiente.toordinal() - 1)
            Trimestre.objects.update_or_create(
                nombre=f'T{numero} 2026',
                defaults={
                    'fecha_inicio': inicio,
                    'fecha_fin': fin,
                    'activo': inicio <= hoy <= fin,
                },
            )
        self.stdout.write(f'  Trimestres: {Trimestre.objects.count()}')

    def _juntas(self):
        creadas = 0
        for delegacion in Delegacion.objects.filter(nombre__in=DELEGACIONES_REALES):
            vecinos = list(Vecino.objects.filter(
                territorio=delegacion, estado=True,
            ).order_by('nombre')[:3])
            if not vecinos:
                continue
            junta, creada = JuntaVecinal.objects.get_or_create(
                nombre=f'Junta de Vecinos {delegacion.nombre}',
                territorio=delegacion,
                defaults={
                    'presidente_vecino': vecinos[0],
                    'presidente': vecinos[0].nombre,
                    'secretario': vecinos[1] if len(vecinos) > 1 else None,
                    'tesorero': vecinos[2] if len(vecinos) > 2 else None,
                    'socios_activos': max(10, len(vecinos) * 5),
                    'activa': True,
                },
            )
            if not junta.presidente_vecino_id:
                junta.presidente_vecino = vecinos[0]
                junta.presidente = vecinos[0].nombre
                junta.save(update_fields=['presidente_vecino', 'presidente'])
            vecinos_ids = list(Vecino.objects.filter(
                territorio=delegacion, junta_vecinal__isnull=True,
            ).order_by('nombre').values_list('pk', flat=True)[:25])
            Vecino.objects.filter(pk__in=vecinos_ids).update(junta_vecinal=junta)
            creadas += int(creada)
        self.stdout.write(f'  Juntas nuevas: {creadas} · total {JuntaVecinal.objects.count()}')

    def _casos(self):
        actualizados = 0
        for caso in CasoSocial.objects.filter(delegacion__isnull=True, vecino__isnull=False).select_related('vecino'):
            caso.delegacion = caso.vecino.territorio
            caso.save(update_fields=['delegacion'])
            actualizados += 1
        for caso in CasoSocial.objects.only('pk', 'rut_vecino').iterator():
            caso._actualizar_prefijos_rut()
        self.stdout.write(f'  Casos con delegación derivada: {actualizados}')

    def _compromisos(self):
        hoy = timezone.localdate()
        actualizados = 0
        for compromiso in Compromiso.objects.select_related('territorio', 'responsable'):
            cambios = []
            if compromiso.estado != Compromiso.ESTADO_REALIZADO and compromiso.fecha_compromiso < hoy + timedelta(days=3):
                compromiso.fecha_compromiso = hoy + timedelta(days=3)
                cambios.append('fecha_compromiso')
            if compromiso.trimestre_id is None:
                trimestre = Trimestre.objects.filter(
                    fecha_inicio__lte=compromiso.fecha_compromiso,
                    fecha_fin__gte=compromiso.fecha_compromiso,
                ).first()
                if trimestre is not None:
                    compromiso.trimestre = trimestre
                    cambios.append('trimestre')
            if compromiso.responsable_id is None:
                funcionario = Funcionario.objects.filter(
                    delegacion=compromiso.territorio, cuenta__isnull=False,
                ).select_related('cuenta').first()
                if funcionario is not None:
                    compromiso.responsable = funcionario.cuenta
                    cambios.append('responsable')
            if cambios:
                compromiso.save(update_fields=cambios)
                actualizados += 1
            if not CompromisoAvance.objects.filter(compromiso=compromiso).exists():
                CompromisoAvance.objects.create(
                    compromiso=compromiso,
                    estado=compromiso.estado,
                    observacion='Normalización de datos convalidables.',
                    usuario=None,
                )
        self.stdout.write(f'  Compromisos normalizados: {actualizados}')

    def _cuentas(self):
        lineas = ['Cuentas de evaluación del SGR', '=' * 40]
        for username, nombre, rol_nombre, delegacion_nombre in CUENTAS:
            rol_asignado = rol.objects.filter(nombre__iexact=rol_nombre, estado=True).first()
            if rol_asignado is None:
                raise CommandError(f'Falta el rol {rol_nombre}; ejecuta crear_roles_base.')
            delegacion = Delegacion.objects.filter(nombre=delegacion_nombre).first() if delegacion_nombre else None
            user = User.objects.filter(username=username).first()
            if user is None:
                user = User(username=username)
                password = f'{secrets.token_urlsafe(18)}Aa1!'
                validate_password(password, user=user)
                user.set_password(password)
                lineas.append(f'{username}: {password}')
            user.email = f'{username}@sgr.local'
            user.first_name = f'Cuenta {nombre}'
            user.last_name = 'Evaluación'
            user.is_active = True
            user.save()

            perfil, _ = SecurityProfile.objects.get_or_create(user=user)
            perfil.delegacion = delegacion
            perfil.correo_verificado = True
            perfil.debe_cambiar_contrasena = True
            perfil.save()
            if delegacion is not None:
                perfil.delegaciones_autorizadas.set([delegacion])
            else:
                perfil.delegaciones_autorizadas.clear()
            UserRole.objects.get_or_create(
                user=user, rol=rol_asignado, defaults={'asignado_por': None},
            )
            Funcionario.objects.update_or_create(
                cuenta=user,
                defaults={
                    'nombre': f'{nombre} Evaluación',
                    'cargo': rol_asignado.nombre,
                    'delegacion': delegacion,
                },
            )
        if len(lineas) > 2:
            destino = Path.home() / 'backups'
            destino.mkdir(parents=True, exist_ok=True)
            archivo = destino / f'credenciales_cvl_{timezone.now():%Y%m%d_%H%M%S}.txt'
            archivo.write_text('\n'.join(lineas) + '\n', encoding='utf-8')
            archivo.chmod(0o600)
            self.stdout.write(self.style.SUCCESS(f'  Credenciales escritas en {archivo} (0600).'))
        self.stdout.write('  Cuentas de evaluación aseguradas: ' + ', '.join(c[0] for c in CUENTAS))

    # ------------------------------------------------------------ verificación
    def _verificar(self):
        errores = []
        for nombre, _ in ITEMS_BASE:
            item = ItemMeta.objects.filter(nombre=nombre).order_by('-periodo__creado_en').first()
            if item is None:
                errores.append(f'Falta el ítem {nombre}')
        for delegacion in Delegacion.objects.filter(nombre__in=DELEGACIONES_REALES):
            activas = ProgramacionPeriodo.objects.filter(
                delegacion=delegacion, estado=ProgramacionPeriodo.ESTADO_ACTIVO,
            ).count()
            if activas != 1:
                errores.append(f'{delegacion.nombre}: {activas} programaciones activas')
        if not Trimestre.objects.filter(
            activo=True, fecha_inicio__lte=timezone.localdate(), fecha_fin__gte=timezone.localdate(),
        ).exists():
            errores.append('No hay trimestre vigente.')
        if errores:
            raise CommandError('Verificación fallida: ' + ' | '.join(errores))

    def _resumen(self):
        self.stdout.write('Resumen actual:')
        self.stdout.write(f'  Delegaciones: {Delegacion.objects.count()}')
        self.stdout.write(f'  Períodos: {Periodo.objects.count()}')
        self.stdout.write(f'  Programaciones: {ProgramacionPeriodo.objects.count()}')
        self.stdout.write(f'  Trimestres: {Trimestre.objects.count()}')
        self.stdout.write(f'  Juntas: {JuntaVecinal.objects.count()}')
        self.stdout.write(f'  Vecinos: {Vecino.objects.count()}')
        self.stdout.write(f'  Compromisos: {Compromiso.objects.count()}')
        self.stdout.write(f'  Casos sociales: {CasoSocial.objects.count()}')
        self.stdout.write(f'  Usuarios: {User.objects.count()}')
