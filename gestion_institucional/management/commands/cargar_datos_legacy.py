"""Migra la información que antes vivía en archivos JSON (y en listas fijas de
las vistas) hacia la base de datos relacional.

Es idempotente: se puede ejecutar varias veces sin duplicar registros.

Uso:
    python manage.py cargar_datos_legacy
"""

import json
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from agenda_colectiva.models import Compromiso
from atencion_social.models import AtencionCaso, CasoSocial
from catalogosApp.models import SubAtencion, TipoAtencion
from configurarMetasApp.models import ItemMeta, Periodo
from ficha_desempeno.models import Funcionario, ItemDesempeno
from gestion_institucional.models import Delegacion
from resumenAlcaldeApp.models import ResumenDelegacion
from sgr_project.crypto import indice_ciego, normalizar_rut
from vecinosApp.models import Vecino

# Antes estaba fija en gestion_institucional/views.py
DELEGACIONES = [
    {'nombre': 'Las Compañías', 'encargado': 'Pablo Cuadra Corrales', 'direccion': 'Esmeralda 2422', 'tipo': 'Urbana', 'color': '#ff8a80'},
    {'nombre': 'La Pampa', 'encargado': 'María Soledad Rojas', 'direccion': 'Larraín Alcalde 3505', 'tipo': 'Urbana', 'color': '#ff5252'},
    {'nombre': 'La Antena - La Florida', 'encargado': 'Elizabeth Villanueva Oyarce', 'direccion': 'Avenida 18 de Septiembre S/N', 'tipo': 'Urbana', 'color': '#e53935'},
    {'nombre': 'Avenida del Mar', 'encargado': 'Rodrigo Fuenzalida Vásquez', 'direccion': 'Avenida del Mar 2500', 'tipo': 'Costera', 'color': '#c62828'},
    {'nombre': 'Centro', 'encargado': 'Manuel Barraza Delgado', 'direccion': 'Cienfuegos 226', 'tipo': 'Urbana/Patrimonial', 'color': '#9e1b1b'},
    {'nombre': 'Rural', 'encargado': 'Alan Von Kretschmann', 'direccion': "O'Higgins 154", 'tipo': 'Rural Dispersa', 'color': '#7f0000'},
]

# Catálogo de tipos de atención (mantenedor)
TIPOS_ATENCION = [
    {'nombre': 'Social', 'descripcion': 'Atención de carácter social'},
    {'nombre': 'Salud', 'descripcion': 'Atención en salud'},
    {'nombre': 'Educación', 'descripcion': 'Atención en educación'},
    {'nombre': 'Vivienda', 'descripcion': 'Atención en vivienda'},
]

# Sub atenciones asociadas a cada tipo
SUBATENCIONES = [
    {'nombre': 'Ayuda social', 'tipo': 'Social'},
    {'nombre': 'Consulta médica', 'tipo': 'Salud'},
    {'nombre': 'Beca municipal', 'tipo': 'Educación'},
    {'nombre': 'Subsidio habitacional', 'tipo': 'Vivienda'},
]

# Vecinos de prueba
VECINOS = [
    {'nombre': 'Ana González', 'rut': '12.345.678-5', 'direccion': 'Av. Balmaceda 120', 'telefono': '+56 9 8765 4321', 'territorio': 'Centro', 'tipo_gestion': 'Solicitud', 'estado': True},
    {'nombre': 'Pedro Rojas', 'rut': '9.876.543-3', 'direccion': "Calle O'Higgins 455", 'telefono': '+56 9 7654 3210', 'territorio': 'Las Compañías', 'tipo_gestion': 'Reclamo', 'estado': True},
    {'nombre': 'Mari Castillo', 'rut': '15.234.567-4', 'direccion': 'Pasaje Los Pinos 83', 'telefono': '+56 9 6543 2109', 'territorio': 'La Pampa', 'tipo_gestion': 'Consulta', 'estado': False},
    {'nombre': 'Luis Herrera', 'rut': '17.456.789-1', 'direccion': 'Av. El Faro 230', 'telefono': '+56 9 5432 1098', 'territorio': 'Avenida del Mar', 'tipo_gestion': 'Orientación', 'estado': True},
]

# Antes estaba fija en resumenAlcaldeApp/views.py
PERIODO_RESUMEN = 'Evaluación de gestión municipal 2026'
RESUMEN = [
    {'delegacion': 'Las Compañías', 'atenciones_diarias': 38, 'actividades_cumplidas': 7, 'cumplimiento_diario': '86', 'avance_meta': '78', 'dias_restantes': 18},
    {'delegacion': 'La Pampa', 'atenciones_diarias': 24, 'actividades_cumplidas': 5, 'cumplimiento_diario': '82', 'avance_meta': '74', 'dias_restantes': 18},
    {'delegacion': 'La Antena - La Florida', 'atenciones_diarias': 31, 'actividades_cumplidas': 6, 'cumplimiento_diario': '89', 'avance_meta': '81', 'dias_restantes': 18},
    {'delegacion': 'Avenida del Mar', 'atenciones_diarias': 19, 'actividades_cumplidas': 4, 'cumplimiento_diario': '76', 'avance_meta': '68', 'dias_restantes': 18},
    {'delegacion': 'Centro', 'atenciones_diarias': 46, 'actividades_cumplidas': 9, 'cumplimiento_diario': '93', 'avance_meta': '88', 'dias_restantes': 18},
    {'delegacion': 'Rural', 'atenciones_diarias': 16, 'actividades_cumplidas': 3, 'cumplimiento_diario': '71', 'avance_meta': '63', 'dias_restantes': 18},
]


def _leer_json(ruta):
    archivo = Path(settings.BASE_DIR) / ruta
    if not archivo.exists():
        return []
    with open(archivo, encoding='utf-8') as handle:
        return json.load(handle)


class Command(BaseCommand):
    help = 'Carga en la base de datos la información que antes estaba en archivos JSON.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--force',
            action='store_true',
            help='Ejecutar aunque DEV_MODE sea False (no recomendado en producción).',
        )

    def handle(self, *args, **options):
        if not settings.DEV_MODE and not options.get('force'):
            raise CommandError(
                'Este comando carga datos de prueba. Usa --force solo si sabes lo que haces en producción.'
            )
        self._delegaciones()
        self._tipos_atencion()
        self._subatenciones()
        self._vecinos()
        self._funcionarios()
        self._compromisos()
        self._casos_sociales()
        self._periodos()
        self._resumen_delegaciones()
        self.stdout.write(self.style.SUCCESS('Migración de datos legacy completada.'))

    # ---------------------------------------------------------------- helpers
    def _delegaciones(self):
        for datos in DELEGACIONES:
            Delegacion.objects.update_or_create(nombre=datos['nombre'], defaults=datos)
        self.stdout.write(f'  Delegaciones: {Delegacion.objects.count()}')

    def _tipos_atencion(self):
        for datos in TIPOS_ATENCION:
            TipoAtencion.objects.update_or_create(nombre=datos['nombre'], defaults=datos)
        self.stdout.write(f'  Tipos de atención: {TipoAtencion.objects.count()}')

    def _subatenciones(self):
        for datos in SUBATENCIONES:
            tipo = TipoAtencion.objects.filter(nombre=datos['tipo']).first()
            if tipo is None:
                continue
            SubAtencion.objects.update_or_create(
                nombre=datos['nombre'],
                tipo_atencion=tipo,
                defaults={'nombre': datos['nombre'], 'tipo_atencion': tipo},
            )
        self.stdout.write(f'  Sub atenciones: {SubAtencion.objects.count()}')

    def _vecinos(self):
        for datos in VECINOS:
            delegacion = Delegacion.objects.filter(nombre=datos['territorio']).first()
            if delegacion is None:
                continue
            Vecino.objects.update_or_create(
                rut_hash=indice_ciego(datos['rut']),
                defaults={
                    'nombre': datos['nombre'],
                    'rut': datos['rut'],
                    'direccion': datos['direccion'],
                    'telefono': datos['telefono'],
                    'territorio': delegacion,
                    'tipo_gestion': datos['tipo_gestion'],
                    'estado': datos['estado'],
                },
            )
        self.stdout.write(f'  Vecinos: {Vecino.objects.count()}')

    def _funcionarios(self):
        for datos in _leer_json('ficha_desempeno/data/funcionarios.json'):
            delegacion = Delegacion.objects.filter(nombre=datos['delegacion']).first()
            funcionario, _ = Funcionario.objects.get_or_create(
                nombre=datos['nombre'],
                defaults={
                    'cargo': datos['cargo'],
                    'delegacion': delegacion,
                    'meta_trimestre': datos['meta_trimestre'],
                    'avance_actual': datos['avance_actual'],
                },
            )
            for item in datos.get('items', []):
                ItemDesempeno.objects.get_or_create(
                    funcionario=funcionario,
                    nombre=item['nombre'],
                    defaults={
                        'meta': item['meta'],
                        'avance': item['avance'],
                        'ponderador': Decimal(str(item['ponderador'])),
                    },
                )
        self.stdout.write(f'  Funcionarios: {Funcionario.objects.count()} / Ítems: {ItemDesempeno.objects.count()}')

    def _compromisos(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        funcionarios = {f.pk: f for f in Funcionario.objects.all()}
        cuentas = {}
        for usuario in User.objects.all():
            completo = f'{usuario.first_name} {usuario.last_name}'.strip().lower()
            if completo:
                cuentas.setdefault(completo, usuario)
            cuentas.setdefault(usuario.username.lower(), usuario)
        for datos in _leer_json('agenda_colectiva/data/tubo_trabajo.json'):
            territorio = Delegacion.objects.filter(nombre=datos['territorio']).first()
            funcionario = funcionarios.get(datos.get('responsable_id'))
            responsable = (
                cuentas.get((funcionario.nombre or '').strip().lower()) if funcionario else None
            )
            Compromiso.objects.get_or_create(
                vecino=datos['vecino'],
                descripcion=datos['descripcion'],
                defaults={
                    'telefono': datos['telefono'],
                    'territorio': territorio,
                    'estado': datos['estado'],
                    'fecha_compromiso': datos['fecha_compromiso'],
                    'responsable': responsable,
                },
            )
        self.stdout.write(f'  Compromisos: {Compromiso.objects.count()}')

    def _casos_sociales(self):
        vecinos_por_rut = {}
        for vecino in Vecino.objects.all():
            vecinos_por_rut.setdefault(normalizar_rut(vecino.rut), []).append(vecino)

        for indice, datos in enumerate(_leer_json('atencion_social/data/casos_sociales.json'), start=1):
            coincidencias = vecinos_por_rut.get(normalizar_rut(datos['rut_vecino']), [])
            vecino = coincidencias[0] if len(coincidencias) == 1 else None
            caso, _ = CasoSocial.objects.update_or_create(
                legacy_id=datos.get('id') or indice,
                defaults={
                    'vecino': vecino,
                    'rut_vecino': vecino.rut if vecino else datos['rut_vecino'],
                    'nombre_vecino': vecino.nombre if vecino else datos['nombre_vecino'],
                    'direccion': vecino.direccion if vecino else datos['direccion'],
                    'telefono': vecino.telefono if vecino else datos['telefono'],
                    'delegacion': vecino.territorio if vecino else None,
                },
            )
            for atencion in datos.get('atenciones', []):
                AtencionCaso.objects.get_or_create(
                    caso=caso,
                    etapa=atencion['etapa'],
                    defaults={
                        'fecha': atencion['fecha'],
                        'servicio': atencion['servicio'],
                        'observacion': atencion['observacion'],
                        'resultado': atencion['resultado'],
                    },
                )
        self.stdout.write(f'  Casos sociales: {CasoSocial.objects.count()} / Atenciones: {AtencionCaso.objects.count()}')

    def _periodos(self):
        for datos in _leer_json('configurarMetasApp/data/data.json'):
            periodo, _ = Periodo.objects.get_or_create(nombre=datos['nombre'], defaults={})
            for item in datos.get('items', []):
                ItemMeta.objects.get_or_create(
                    periodo=periodo,
                    nombre=item['nombre'],
                    defaults={
                        'meta': Decimal(str(item['meta'])),
                        'ponderacion': Decimal(str(item['ponderacion'])),
                    },
                )
        self.stdout.write(f'  Períodos: {Periodo.objects.count()} / Ítems de meta: {ItemMeta.objects.count()}')

    def _resumen_delegaciones(self):
        for datos in RESUMEN:
            delegacion = Delegacion.objects.filter(nombre=datos['delegacion']).first()
            if delegacion is None:
                continue
            ResumenDelegacion.objects.get_or_create(
                delegacion=delegacion,
                periodo=PERIODO_RESUMEN,
                defaults={
                    'atenciones_diarias': datos['atenciones_diarias'],
                    'actividades_cumplidas': datos['actividades_cumplidas'],
                    'cumplimiento_diario': Decimal(datos['cumplimiento_diario']),
                    'avance_meta': Decimal(datos['avance_meta']),
                    'dias_restantes': datos['dias_restantes'],
                },
            )
        self.stdout.write(f'  Resúmenes por delegación: {ResumenDelegacion.objects.count()}')
