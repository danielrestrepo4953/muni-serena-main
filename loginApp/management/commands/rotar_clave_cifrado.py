import os

from cryptography.fernet import Fernet
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from agenda_colectiva.models import ComentarioCompromiso, Compromiso, CompromisoAvance
from atencion_social.models import AtencionCaso, CasoSocial
from ActividadesApp.models import Actividad, VerificacionActividad
from correspondenciaApp.models import Carta
from evidenciasApp.models import Evidencia
from loginApp.models import SecurityProfile
from sgr_project.crypto import (
    desencriptar_con_clave, encriptar_con_clave, huella_rut_con_clave,
    huellas_prefijos_rut_con_clave, indice_ciego_con_clave,
)
from usuariosCRUDApp.models import usuario
from vecinosApp.models import JuntaVecinal, Vecino, VecinoRutPrefijo
from atencion_social.models import CasoSocialRutPrefijo

MODELOS = [
    {'modelo': CasoSocial, 'campos': ['rut_vecino', 'direccion', 'telefono'], 'hash': ('rut_vecino', 'rut_vecino_hash')},
    {'modelo': AtencionCaso, 'campos': ['observacion'], 'hash': None},
    {'modelo': Compromiso, 'campos': ['telefono', 'comentario_revision'], 'hash': None},
    {'modelo': ComentarioCompromiso, 'campos': ['contenido'], 'hash': None},
    {'modelo': CompromisoAvance, 'campos': ['observacion'], 'hash': None},
    {'modelo': Carta, 'campos': ['fono_contacto', 'observacion'], 'hash': None},
    {'modelo': Evidencia, 'campos': ['observacion'], 'hash': None},
    {'modelo': VerificacionActividad, 'campos': ['observacion'], 'hash': None},
    {'modelo': usuario, 'campos': ['correo', 'telefono'], 'hash': ('correo', 'correo_hash')},
    {'modelo': SecurityProfile, 'campos': ['rut', 'totp_secret'], 'hash': ('rut', 'rut_hash')},
    {'modelo': Vecino, 'campos': ['rut', 'direccion', 'telefono'], 'hash': ('rut', 'rut_hash')},
    {'modelo': JuntaVecinal, 'campos': ['direccion', 'telefono'], 'hash': None},
    {'modelo': Actividad, 'campos': ['telefono'], 'hash': None},
]


class Command(BaseCommand):
    help = 'Rota la clave de cifrado: descifra con la clave actual y recifra con la nueva.'

    def add_arguments(self, parser):
        parser.add_argument('--new-key', help='Nueva clave Fernet (base64url). Si se omite, se genera una.')
        parser.add_argument(
            '--output',
            help='Archivo seguro (permisos 600) donde guardar la nueva clave generada. '
                 'Obligatorio si no se entrega --new-key.',
        )
        parser.add_argument('--force', action='store_true', help='Ejecutar aunque DEV_MODE sea False.')
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Descifra y valida todos los campos, pero no escribe ni genera clave.',
        )

    def _guardar_clave(self, destino, new_key):
        ruta = os.path.expanduser(destino)
        try:
            descriptor = os.open(
                ruta,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
        except FileExistsError:
            raise CommandError(f'El archivo {ruta} ya existe; elige otra ruta.')
        except OSError as error:
            raise CommandError(f'No se pudo escribir {ruta}: {error}')
        with os.fdopen(descriptor, 'w') as archivo:
            archivo.write(f'{new_key}\n')
        os.chmod(ruta, 0o600)
        return ruta

    def handle(self, *args, **options):
        if not settings.DEV_MODE and not options.get('force') and not options.get('dry_run'):
            raise CommandError(
                'La rotación es irreversible sin la clave anterior. Usa --force en producción.'
            )
        if (
            not options.get('dry_run')
            and not options.get('new_key')
            and not options.get('output')
        ):
            raise CommandError(
                'Antes de rotar, indica --output RUTA_SEGURA para guardar la nueva '
                'clave. No se imprime por pantalla.'
            )

        old_key = os.getenv('FIELD_ENCRYPTION_KEY') or settings.SECRET_KEY
        new_key = options.get('new_key')
        if new_key:
            try:
                Fernet(new_key.encode())
            except (ValueError, TypeError):
                raise CommandError('--new-key no es una clave Fernet válida.')
        else:
            new_key = Fernet.generate_key().decode()

        dry_run = options.get('dry_run')
        ruta_clave = None
        if not dry_run and not options.get('new_key'):
            ruta_clave = self._guardar_clave(options['output'], new_key)
            self.stdout.write(self.style.SUCCESS(
                f'Clave nueva guardada en {ruta_clave} (permisos 600) antes de rotar.'
            ))

        total = 0
        for entrada in MODELOS:
            modelo = entrada['modelo']
            tabla = modelo._meta.db_table
            campos = entrada['campos']
            hash_conf = entrada['hash']
            with connection.cursor() as cursor:
                # Tabla y campos provienen de _meta del modelo, no del usuario.
                cursor.execute(f'SELECT id, {", ".join(campos)} FROM {tabla}')  # nosec B608
                for fila in cursor.fetchall():
                    row_id = fila[0]
                    planos = {}
                    updates = []
                    params = []
                    for idx, campo in enumerate(campos, start=1):
                        valor = fila[idx]
                        if not valor:
                            continue
                        plano = desencriptar_con_clave(valor, old_key)
                        planos[campo] = plano
                        updates.append(f'{campo} = %s')
                        params.append(encriptar_con_clave(plano, new_key))
                    if hash_conf and hash_conf[0] in planos:
                        if hash_conf[0] in ('rut', 'rut_vecino'):
                            huella = huella_rut_con_clave(planos[hash_conf[0]], new_key)
                        else:
                            huella = indice_ciego_con_clave(planos[hash_conf[0]], new_key)
                        updates.append(f'{hash_conf[1]} = %s')
                        params.append(huella)
                    if updates:
                        total += 1
                        if not dry_run:
                            params.append(row_id)
                            # Tabla y campos provienen de _meta del modelo, no del usuario.
                            cursor.execute(
                                f'UPDATE {tabla} SET {", ".join(updates)} WHERE id = %s',  # nosec B608
                                params,
                            )
                    if modelo is Vecino and 'rut' in planos and not dry_run:
                        using = connection.alias
                        VecinoRutPrefijo.objects.using(using).filter(vecino_id=row_id).delete()
                        VecinoRutPrefijo.objects.using(using).bulk_create([
                            VecinoRutPrefijo(vecino_id=row_id, longitud=longitud, huella=huella)
                            for longitud, huella in huellas_prefijos_rut_con_clave(planos['rut'], new_key)
                        ])
                    if modelo is CasoSocial and 'rut_vecino' in planos and not dry_run:
                        using = connection.alias
                        CasoSocialRutPrefijo.objects.using(using).filter(caso_id=row_id).delete()
                        CasoSocialRutPrefijo.objects.using(using).bulk_create([
                            CasoSocialRutPrefijo(caso_id=row_id, longitud=longitud, huella=huella)
                            for longitud, huella in huellas_prefijos_rut_con_clave(planos['rut_vecino'], new_key)
                        ])

        if dry_run:
            self.stdout.write(self.style.SUCCESS(
                f'Dry-run: {total} registros descifrados y validados; no se escribió nada.'
            ))
            return

        self.stdout.write(self.style.SUCCESS(f'Registros rotados: {total}'))
        if ruta_clave:
            self.stdout.write(self.style.SUCCESS(
                f'Clave nueva en {ruta_clave}. Actualiza FIELD_ENCRYPTION_KEY y reinicia el servicio.'
            ))
        else:
            self.stdout.write('Actualiza FIELD_ENCRYPTION_KEY en el .env con la clave proporcionada.')
