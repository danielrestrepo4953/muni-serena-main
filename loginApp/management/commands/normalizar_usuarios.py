"""Normaliza los nombres de usuario existentes al formato del sistema.

El sistema genera usuarios solo con letras y dígitos (sin espacios, puntos,
acentos ni símbolos). Este comando limpia cuentas históricas y resuelve
colisiones sin tocar contraseñas ni roles.

    python manage.py normalizar_usuarios            # vista previa
    python manage.py normalizar_usuarios --apply    # aplica los cambios
"""

import re
import unicodedata

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction


def normalizar_username(valor, limite=30):
    base = unicodedata.normalize('NFKD', valor or '').encode('ascii', 'ignore').decode()
    base = re.sub(r'[^a-z0-9]', '', base.lower())
    base = base.lstrip('0123456789') or 'usuario'
    return base[:limite]


class Command(BaseCommand):
    help = 'Normaliza los nombres de usuario (sin espacios, acentos ni símbolos).'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Guarda los cambios.')
        parser.add_argument('--limite', type=int, default=30, help='Largo máximo del usuario.')

    def handle(self, *args, **options):
        User = get_user_model()
        limite = max(8, options['limite'])
        cambios = []
        ocupados = set(User.objects.values_list('username', flat=True))

        for user in User.objects.order_by('pk'):
            propuesto = normalizar_username(user.username, limite)
            if propuesto == user.username:
                continue
            candidato = propuesto
            contador = 1
            while candidato in ocupados and candidato != user.username:
                contador += 1
                candidato = f'{propuesto[:limite - len(str(contador))]}{contador}'
            ocupados.discard(user.username)
            ocupados.add(candidato)
            cambios.append((user, user.username, candidato))

        if not cambios:
            self.stdout.write(self.style.SUCCESS('Todos los usuarios ya están normalizados.'))
            return

        for user, anterior, nuevo in cambios:
            self.stdout.write(f'  {anterior} -> {nuevo} (id {user.pk})')

        if not options['apply']:
            self.stdout.write(self.style.WARNING(
                f'Vista previa: {len(cambios)} usuarios cambiarían. Usa --apply para guardar.'
            ))
            return

        with transaction.atomic():
            for user, anterior, nuevo in cambios:
                user.username = nuevo
                user.save(update_fields=['username'])
                self.stdout.write(f'  Actualizado: {anterior} -> {nuevo}')
        self.stdout.write(self.style.SUCCESS(f'{len(cambios)} usuarios normalizados.'))
