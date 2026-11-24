from django.core.management.base import BaseCommand
from django.db import DEFAULT_DB_ALIAS, connections, transaction

from correspondenciaApp.models import Carta


class Command(BaseCommand):
    help = (
        'Previsualiza o elimina todas las cartas históricas; conserva los compromisos de '
        'Agenda y los archivos adjuntos almacenados.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--database',
            default=DEFAULT_DB_ALIAS,
            choices=connections,
            help='Indica la base de datos donde se realizará la limpieza.',
        )
        parser.add_argument(
            '--apply',
            action='store_true',
            help='Elimina todas las cartas; sin esta opción solo muestra una vista previa.',
        )

    def handle(self, *args, **options):
        connection = connections[options['database']]
        tabla = connection.ops.quote_name(Carta._meta.db_table)
        pk = connection.ops.quote_name(Carta._meta.pk.column)
        codigo = connection.ops.quote_name(Carta._meta.get_field('codigo').column)
        filas = []

        with connection.cursor() as cursor:
            # Tabla/columnas provienen de _meta y quote_name, no del usuario.
            cursor.execute(f'SELECT {pk}, {codigo} FROM {tabla} ORDER BY {pk}')  # nosec B608
            filas = cursor.fetchall()

        self.stdout.write(f'Cartas históricas encontradas: {len(filas)}.')
        for carta_id, codigo_carta in filas:
            self.stdout.write(f'  ID {carta_id}: {codigo_carta}')

        if not options['apply']:
            self.stdout.write(self.style.WARNING(
                'Vista previa; no se realizaron cambios. Usa --apply para eliminar todas las '
                'cartas. Los compromisos y archivos adjuntos se conservarán.'
            ))
            return

        with transaction.atomic(using=connection.alias):
            with connection.cursor() as cursor:
                # Tabla proviene de _meta y quote_name, no del usuario.
                cursor.execute(f'DELETE FROM {tabla}')  # nosec B608
                borradas = cursor.rowcount
        self.stdout.write(self.style.SUCCESS(
            f'Se eliminaron {borradas} cartas. Los compromisos de Agenda y archivos adjuntos '
            'se conservaron.'
        ))
