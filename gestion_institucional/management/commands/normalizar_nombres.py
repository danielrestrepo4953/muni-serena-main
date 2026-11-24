"""Normaliza nombres históricos para que cumplan las reglas del sistema.

Elimina números y símbolos de nombres de vecinos, funcionarios y registros
relacionados, sin tocar RUT ni otros identificadores.

    python manage.py normalizar_nombres            # vista previa
    python manage.py normalizar_nombres --apply    # aplica
"""

import re

from django.core.management.base import BaseCommand
from django.db import transaction


def limpiar_nombre(valor):
    texto = re.sub(r'[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ ]', ' ', str(valor or ''))
    texto = re.sub(r'\s+', ' ', texto).strip()
    return texto


class Command(BaseCommand):
    help = 'Quita números y símbolos de los nombres para cumplir validar_nombre.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Guarda los cambios.')

    def handle(self, *args, **options):
        from ActividadesApp.models import Actividad
        from agenda_colectiva.models import Compromiso
        from atencionCiudadanaApp.models import AtencionCiudadana
        from atencion_social.models import CasoSocial
        from correspondenciaApp.models import Carta
        from evidenciasApp.models import Evidencia
        from ficha_desempeno.models import Funcionario
        from vecinosApp.models import JuntaVecinal, Vecino

        objetivos = [
            (Vecino, 'nombre', 'vecinos'),
            (Funcionario, 'nombre', 'funcionarios'),
            (Compromiso, 'vecino', 'compromisos'),
            (Actividad, 'contacto', 'actividades'),
            (CasoSocial, 'nombre_vecino', 'casos sociales'),
            (JuntaVecinal, 'presidente', 'juntas (presidente)'),
            (AtencionCiudadana, 'solicitante', 'atenciones ciudadanas'),
            (Carta, 'remitente', 'cartas'),
            (Evidencia, 'responsable', 'evidencias'),
        ]

        cambios = []
        for modelo, campo, etiqueta in objetivos:
            for obj in modelo.objects.all().only('pk', campo):
                original = getattr(obj, campo) or ''
                limpio = limpiar_nombre(original)
                if not limpio or len(limpio) < 3:
                    continue
                if limpio != original:
                    cambios.append((modelo, campo, obj.pk, original, limpio, etiqueta))

        if not cambios:
            self.stdout.write(self.style.SUCCESS('No hay nombres que normalizar.'))
            return

        for _modelo, _campo, pk, original, limpio, etiqueta in cambios[:40]:
            self.stdout.write(f'  {etiqueta} #{pk}: «{original}» → «{limpio}»')
        if len(cambios) > 40:
            self.stdout.write(f'  ... y {len(cambios) - 40} más')

        if not options['apply']:
            self.stdout.write(self.style.WARNING(
                f'Vista previa: {len(cambios)} nombres cambiarían. Usa --apply para guardar.'
            ))
            return

        with transaction.atomic():
            for modelo, campo, pk, _original, limpio, _etiqueta in cambios:
                modelo.objects.filter(pk=pk).update(**{campo: limpio})
        self.stdout.write(self.style.SUCCESS(f'{len(cambios)} nombres normalizados.'))
