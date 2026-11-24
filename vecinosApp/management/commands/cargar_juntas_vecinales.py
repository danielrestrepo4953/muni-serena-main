"""Carga la base de juntas vecinales desde una planilla Excel o CSV (idempotente).

La planilla de origen ("base datos JJVV sin verificar") trae las columnas:
ORGANIZACIONES, DOMICILIO LEGAL, TERRIT. DELEG., SOCIOS ACTIVOS, FECHA CONSTIT.,
Nº REG. P.J., FECHA INSCRIPC EN REG. y REG. DIR. Nº.
"""

import csv
import os
import re
import unicodedata
from datetime import date, datetime

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from vecinosApp.models import JuntaVecinal

ALIAS_TERRITORIOS = {
    'cias': 'Las Compañías',
    'companias': 'Las Compañías',
    'centro': 'Centro',
    'pampa': 'La Pampa',
    'rural': 'Rural',
    'antena': 'La Antena - La Florida',
    'la antena': 'La Antena - La Florida',
    'la florida': 'La Antena - La Florida',
    'alfalfares': 'La Antena - La Florida',
    'av del mar': 'Avenida del Mar',
    'avenida del mar': 'Avenida del Mar',
}

COLUMNAS = {
    'organizaciones': 'nombre',
    'domicilio legal': 'direccion',
    'territ deleg': 'territorio',
    'socios activos': 'socios_activos',
    'fecha constit': 'fecha_constitucion',
    'n reg pj': 'numero_personalidad_juridica',
    'fecha inscripc en reg': 'fecha_inscripcion',
    'reg dir n': 'numero_registro_directorio',
}


def _sin_acentos(texto):
    return ''.join(c for c in unicodedata.normalize('NFKD', texto or '') if not unicodedata.combining(c))


def limpiar(texto):
    """Sanitiza celdas: quita controles y espacios redundantes."""
    if texto is None:
        return ''
    texto = str(texto)
    texto = ''.join(ch for ch in texto if ch == '\n' or ch.isprintable())
    texto = re.sub(r'\s+', ' ', texto).strip()
    return texto


def _clave_columna(cabecera):
    base = _sin_acentos(limpiar(cabecera).lower())
    base = base.replace('.', '').replace('º', '').replace('n°', 'n').replace('#', '')
    base = re.sub(r'\s+', ' ', base).strip()
    return COLUMNAS.get(base)


def _fecha(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    texto = limpiar(valor)
    for formato in ('%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y'):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    return None


def _entero(valor):
    try:
        return int(float(str(valor).strip()))
    except (TypeError, ValueError):
        return None


class Command(BaseCommand):
    help = 'Carga juntas vecinales desde una planilla Excel/CSV (idempotente).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--archivo',
            default=os.path.join(settings.BASE_DIR, 'data', 'base_juntas_vecinales.xlsx'),
            help='Ruta de la planilla (.xlsx o .csv).',
        )
        parser.add_argument('--limite', type=int, default=0, help='Máximo de filas a procesar (0 = todas).')
        parser.add_argument('--dry-run', action='store_true', help='Solo informar, sin escribir en la base.')
        parser.add_argument(
            '--crear-delegaciones', action='store_true',
            help='Crea la delegación cuando el territorio no existe o no está en los alias.',
        )
        parser.add_argument(
            '--territorio-default', default='',
            help='Delegación a usar cuando la fila no trae territorio reconocible.',
        )

    def handle(self, *args, **options):
        archivo = options['archivo']
        if not os.path.exists(archivo):
            raise CommandError(f'No se encontró el archivo: {archivo}')

        filas = self._leer(archivo)
        limite = options['limite']
        if limite:
            filas = filas[:limite]

        creadas = actualizadas = saltadas = 0
        for fila in filas:
            nombre = limpiar(fila.get('nombre'))
            if not nombre:
                saltadas += 1
                continue

            territorio = self._territorio(
                fila.get('territorio'), options['crear_delegaciones'], options['territorio_default'],
            )
            if territorio is None:
                self.stderr.write(f'  - Sin territorio reconocible: "{limpiar(fila.get("territorio"))}" ({nombre})')
                saltadas += 1
                continue

            if options['dry_run']:
                self.stdout.write(f'  [dry] {nombre} -> {territorio}')
                continue

            _, creada = JuntaVecinal.objects.update_or_create(
                nombre=nombre,
                territorio=territorio,
                defaults={
                    'direccion': limpiar(fila.get('direccion')),
                    'numero_personalidad_juridica': limpiar(fila.get('numero_personalidad_juridica')),
                    'numero_registro_directorio': limpiar(fila.get('numero_registro_directorio')),
                    'socios_activos': _entero(fila.get('socios_activos')),
                    'fecha_constitucion': _fecha(fila.get('fecha_constitucion')),
                    'fecha_inscripcion': _fecha(fila.get('fecha_inscripcion')),
                },
            )
            creadas += int(creada)
            actualizadas += int(not creada)

        if not options['dry_run']:
            self.stdout.write(self.style.SUCCESS(
                f'Juntas: {creadas} creadas, {actualizadas} actualizadas, {saltadas} saltadas.',
            ))
        else:
            self.stdout.write(self.style.WARNING(f'Dry-run: {len(filas)} filas leídas, {saltadas} saltadas.'))

    def _territorio(self, valor, crear, default=''):
        from gestion_institucional.models import Delegacion

        clave = _sin_acentos(limpiar(valor).lower())
        if not clave:
            if default:
                return Delegacion.objects.filter(nombre__iexact=default).first()
            return None
        nombre = ALIAS_TERRITORIOS.get(clave)
        if nombre:
            delegacion = Delegacion.objects.filter(nombre__iexact=nombre).first()
            if delegacion:
                return delegacion
        delegacion = Delegacion.objects.filter(nombre__iexact=limpiar(valor)).first()
        if delegacion:
            return delegacion
        for candidata in Delegacion.objects.all():
            if clave in _sin_acentos(candidata.nombre.lower()):
                return candidata
        if crear:
            return Delegacion.objects.create(
                nombre=limpiar(valor).title(),
                encargado='Por asignar',
                direccion='',
            )
        return None

    def _leer(self, archivo):
        if archivo.lower().endswith('.csv'):
            return self._leer_csv(archivo)
        return self._leer_xlsx(archivo)

    def _leer_csv(self, archivo):
        with open(archivo, newline='', encoding='utf-8-sig') as f:
            lector = csv.DictReader(f, delimiter=';')
            return [self._normalizar(fila) for fila in lector]

    def _leer_xlsx(self, archivo):
        try:
            import openpyxl
        except ImportError as exc:  # pragma: no cover
            raise CommandError('Se requiere openpyxl para leer .xlsx (pip install openpyxl).') from exc

        wb = openpyxl.load_workbook(archivo, data_only=True)
        ws = wb.active
        filas = ws.iter_rows(values_only=True)
        cabeceras = next(filas, None)
        if cabeceras is None:
            return []
        mapa = {}
        for indice, cabecera in enumerate(cabeceras):
            campo = _clave_columna(cabecera)
            if campo:
                mapa[indice] = campo
        resultado = []
        for cruda in filas:
            fila = {}
            for indice, campo in mapa.items():
                fila[campo] = cruda[indice] if indice < len(cruda) else None
            resultado.append(fila)
        return resultado

    def _normalizar(self, fila):
        resultado = {}
        for cabecera, valor in fila.items():
            campo = _clave_columna(cabecera)
            if campo:
                resultado[campo] = valor
        return resultado
