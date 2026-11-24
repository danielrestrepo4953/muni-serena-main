"""Carga datos masivos para la Evaluación 3 (concordancia con la pauta).

Pobla:
- Juntas vecinales desde CSV (base JJVV).
- Vecinos vinculados a juntas.
- Trimestres (calendario trimestral).
- Cartas (tubo de cartas).
- Actividades (registro de actividades / desempeño).
- Reconocimientos (felicitaciones/penalizaciones).
- Asigna trimestre a los compromisos existentes (para el calendario).

Es idempotente (usa prefijos y claves naturales).

    python manage.py cargar_datos_eval3
"""

import csv
import os
import random
from datetime import date, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from agenda_colectiva.models import Compromiso
from correspondenciaApp.models import Carta
from correspondenciaApp.services import crear_compromiso_automatico
from calendarioApp.models import Trimestre
from configurarMetasApp.models import ItemMeta
from ActividadesApp.models import Actividad
from ficha_desempeno.models import Funcionario, ItemDesempeno, Reconocimiento
from gestion_institucional.models import Delegacion
from rolCRUDApp.models import rol
from usuariosCRUDApp.models import usuario, UsuarioItem
from vecinosApp.models import JuntaVecinal, Vecino

NOMBRES = [
    'José', 'María', 'Juan', 'Camila', 'Luis', 'Francisca', 'Carlos', 'Valentina',
    'Pedro', 'Antonia', 'Diego', 'Javiera', 'Sebastián', 'Constanza', 'Matías',
    'Catalina', 'Felipe', 'Fernanda', 'Ignacio', 'Isidora', 'Rodrigo', 'Amanda',
    'Cristián', 'Daniela', 'Andrés', 'Paulina', 'Mauricio', 'Carolina',
]
APELLIDOS = [
    'González', 'Muñoz', 'Rojas', 'Díaz', 'Pérez', 'Soto', 'Contreras', 'Silva',
    'Martínez', 'Sepúlveda', 'Morales', 'Rodríguez', 'López', 'Fuentes',
    'Hernández', 'Torres', 'Araya', 'Flores', 'Espinoza', 'Valenzuela',
    'Castillo', 'Reyes', 'Vergara', 'Cortés',
]
CALLES = [
    'Pasaje Los Aromos', 'Calle Balmaceda', 'Avenida Francisco de Aguirre',
    'Calle Juan Bohón', 'Pasaje Las Palmeras', 'Calle Gabriel González Videla',
    'Avenida del Mar', 'Calle Los Carrera', 'Pasaje El Olivo', 'Calle Prat',
]
ASUNTOS = [
    'Solicitud de reparación de luminaria', 'Poda de árboles en espacio público',
    'Retiro de escombros en sitio eriazo', 'Mejoramiento de vereda peatonal',
    'Instalación de señalética de tránsito', 'Habilitación de sede vecinal',
    'Campaña de limpieza de microbasural', 'Evento comunitario en plaza',
]
DESCRIPCIONES = [
    'Atención de usuario presencial', 'Visita a junta de vecinos',
    'Coordinación de operativo de limpieza', 'Entrega de beneficio social',
    'Taller comunitario en sede vecinal', 'Reunión con dirigentes territoriales',
    'Seguimiento de caso social', 'Elaboración de informe mensual',
]


def digito_verificador(cuerpo):
    suma, mult = 0, 2
    for digito in reversed(str(cuerpo)):
        suma += int(digito) * mult
        mult = 2 if mult == 7 else mult + 1
    resto = 11 - (suma % 11)
    return 'K' if resto == 10 else ('0' if resto == 11 else str(resto))


def rut(base, n):
    cuerpo = base + n
    return f'{cuerpo}-{digito_verificador(cuerpo)}'


class Command(BaseCommand):
    help = 'Carga datos masivos para la Evaluación 3 (juntas, vecinos, cartas, trimestres, actividades).'

    def add_arguments(self, parser):
        parser.add_argument('--vecinos', type=int, default=300)
        parser.add_argument('--cartas', type=int, default=200)
        parser.add_argument('--actividades', type=int, default=200)
        parser.add_argument('--reconocimientos', type=int, default=50)
        parser.add_argument(
            '--juntas-csv', type=str,
            default=os.getenv('SGR_JUNTAS_CSV', ''),
            help=(
                'Ruta externa al CSV de juntas vecinales. No se versiona en el '
                'repositorio porque contiene datos personales.'
            ),
        )

    def handle(self, *args, **options):
        if not options['juntas_csv'] or not os.path.exists(options['juntas_csv']):
            raise CommandError(
                'Proporciona --juntas-csv con un archivo fuera del repositorio. '
                'El CSV con datos personales no se versiona.',
            )
        delegaciones = {d.nombre: d for d in Delegacion.objects.filter(activo=True)}
        if not delegaciones:
            raise CommandError('No hay delegaciones activas. Corre cargar_datos_legacy primero.')

        resumen = [
            ('juntas', self._importar_juntas(options['juntas_csv'], delegaciones)),
            ('trimestres', self._crear_trimestres()),
            ('vecinos', self._crear_vecinos(options['vecinos'])),
            ('cartas', self._crear_cartas(options['cartas'], list(delegaciones.values()))),
            ('actividades', self._crear_actividades(options['actividades'])),
            ('reconocimientos', self._crear_reconocimientos(options['reconocimientos'])),
            ('compromisos con trimestre', self._asignar_trimestres()),
            ('items asignados a roles', self._asignar_items_roles()),
            ('items asignados a usuarios', self._asignar_items_usuarios()),
        ]
        self.stdout.write(self.style.SUCCESS('Datos Eval 3:'))
        for etiqueta, cantidad in resumen:
            self.stdout.write(f'  {etiqueta}: {cantidad}')

    def _importar_juntas(self, ruta, delegaciones):
        if not os.path.exists(ruta):
            raise CommandError(f'No existe el CSV de juntas: {ruta}')
        creadas = 0
        with open(ruta, encoding='utf-8') as archivo:
            for fila in csv.DictReader(archivo):
                nombre = (fila.get('nombre') or '').strip()
                if not nombre:
                    continue
                delegacion = delegaciones.get((fila.get('territorio') or '').strip())
                if delegacion is None:
                    continue
                socios = fila.get('socios_activos') or '0'
                try:
                    socios_activos = int(float(socios))
                except (TypeError, ValueError):
                    socios_activos = 0
                _, creado = JuntaVecinal.objects.update_or_create(
                    nombre=nombre,
                    defaults={
                        'numero_personalidad_juridica': (fila.get('numero_personalidad_juridica') or '').strip(),
                        'direccion': (fila.get('direccion') or '').strip(),
                        'territorio': delegacion,
                        'presidente': (fila.get('presidente') or '').strip(),
                        'telefono': (fila.get('telefono') or '').strip(),
                        'socios_activos': socios_activos,
                        'activa': (fila.get('activa') or '1') in ('1', 'true', 'True', 'TRUE'),
                    },
                )
                creadas += int(creado)
        return creadas

    def _crear_trimestres(self):
        creados = 0
        rangos = [
            ('T1 2026', date(2026, 1, 1), date(2026, 3, 31)),
            ('T2 2026', date(2026, 4, 1), date(2026, 6, 30)),
            ('T3 2026', date(2026, 7, 1), date(2026, 9, 30)),
            ('T4 2026', date(2026, 10, 1), date(2026, 12, 31)),
        ]
        for nombre, inicio, fin in rangos:
            _, creado = Trimestre.objects.get_or_create(
                nombre=nombre, defaults={'fecha_inicio': inicio, 'fecha_fin': fin, 'activo': True},
            )
            creados += int(creado)
        return creados

    def _crear_vecinos(self, objetivo):
        juntas = list(JuntaVecinal.objects.select_related('territorio').all())
        if not juntas:
            self.stdout.write(self.style.WARNING('No hay juntas para vincular vecinos.'))
            return 0
        # Datos demo deterministas; no se usa para criptografía.
        azar = random.Random(2026)  # nosec B311
        existentes = Vecino.objects.filter(nombre__startswith='Eval3 ').count()
        creados = 0
        for i in range(existentes, objetivo):
            junta = juntas[i % len(juntas)]
            Vecino.objects.create(
                nombre=f'Eval3 {NOMBRES[i % len(NOMBRES)]} {APELLIDOS[i % len(APELLIDOS)]} {i + 1:04d}',
                rut=rut(19000000, i),
                direccion=f'{azar.choice(CALLES)} {100 + i}, La Serena',
                telefono=f'+569{(i * 53) % 100000000:08d}',
                territorio=junta.territorio,
                junta_vecinal=junta,
                tipo_gestion=Vecino.TIPOS_GESTION[i % len(Vecino.TIPOS_GESTION)][0],
                estado=(i % 12 != 0),
            )
            creados += 1
        return creados

    def _crear_cartas(self, objetivo, delegaciones):
        # Datos demo deterministas; no se usa para criptografía.
        azar = random.Random(2027)  # nosec B311
        existentes = Carta.objects.count()
        creados = 0
        for i in range(existentes, objetivo):
            carta = Carta(
                fecha_recepcion=date(2026, 1, 1) + timedelta(days=i % 300),
                remitente=f'{NOMBRES[i % len(NOMBRES)]} {APELLIDOS[i % len(APELLIDOS)]}',
                asunto=azar.choice(ASUNTOS),
                dirigida_a='Alcaldesa',
                territorio=delegaciones[i % len(delegaciones)],
                responsable=Funcionario.objects.filter(
                    delegacion=delegaciones[i % len(delegaciones)],
                ).first(),
                estado=Carta.ESTADOS[i % len(Carta.ESTADOS)][0],
                dias_plazo=15,
            )
            if carta.responsable is None:
                raise CommandError(
                    f'No hay un funcionario asignado a {carta.territorio} para registrar cartas de prueba.'
                )
            carta.compromiso = crear_compromiso_automatico(carta)
            carta.compromiso_creado_automaticamente = True
            carta.save()
            creados += 1
        return creados

    def _crear_actividades(self, objetivo):
        funcionarios = list(
            Funcionario.objects.select_related('cuenta').prefetch_related('items').all()
        )
        if not funcionarios:
            self.stdout.write(self.style.WARNING('No hay funcionarios; omite actividades.'))
            return 0
        existentes = Actividad.objects.count()
        creados = 0
        for i in range(existentes, objetivo):
            funcionario = funcionarios[i % len(funcionarios)]
            items = list(funcionario.items.all())
            item = items[i % len(items)] if items else None
            if funcionario.cuenta_id is None or item is None:
                continue
            descripcion = DESCRIPCIONES[i % len(DESCRIPCIONES)]
            Actividad.objects.create(
                cuenta=funcionario.cuenta,
                funcionario=funcionario,
                fecha=date(2026, 1, 1) + timedelta(days=i % 300),
                descripcion=f'{item.nombre}: {descripcion} ({funcionario.nombre})',
                contacto=funcionario.nombre[:120],
                telefono='',
                item=item,
                cantidad=(i % 7) + 1,
                estado=Actividad.ESTADO_PENDIENTE,
            )
            creados += 1
        return creados

    def _crear_reconocimientos(self, objetivo):
        funcionarios = list(Funcionario.objects.all())
        if not funcionarios:
            self.stdout.write(self.style.WARNING('No hay funcionarios; omite reconocimientos.'))
            return 0
        existentes = Reconocimiento.objects.count()
        creados = 0
        for i in range(existentes, objetivo):
            Reconocimiento.objects.create(
                funcionario=funcionarios[i % len(funcionarios)],
                tipo=Reconocimiento.TIPOS[i % len(Reconocimiento.TIPOS)][0],
                motivo=f'Reconocimiento Eval3 {i + 1:04d}',
                fecha=date(2026, 1, 1) + timedelta(days=i % 300),
            )
            creados += 1
        return creados

    def _asignar_trimestres(self):
        trimestres = list(Trimestre.objects.order_by('fecha_inicio'))
        if not trimestres:
            return 0
        asignados = 0
        for i, compromiso in enumerate(Compromiso.objects.filter(trimestre__isnull=True)):
            compromiso.trimestre = trimestres[i % len(trimestres)]
            compromiso.save(update_fields=['trimestre'])
            asignados += 1
        return asignados

    def _asignar_items_roles(self):
        items = list(ItemMeta.objects.all())
        roles = list(rol.objects.filter(estado=True))
        if not items or not roles:
            return 0
        asignados = 0
        for i, rol_obj in enumerate(roles):
            for j in range(3):
                item = items[(i + j) % len(items)]
                if not rol_obj.items.filter(pk=item.pk).exists():
                    rol_obj.items.add(item)
                    asignados += 1
        return asignados

    def _asignar_items_usuarios(self):
        items = list(ItemMeta.objects.all())
        usuarios = list(usuario.objects.all())
        if not items or not usuarios:
            return 0
        asignados = 0
        for i, usr in enumerate(usuarios):
            for j in range(2):
                item = items[(i + j) % len(items)]
                _, creado = UsuarioItem.objects.get_or_create(
                    usuario=usr, item=item, defaults={'activo': True},
                )
                asignados += int(creado)
        return asignados
