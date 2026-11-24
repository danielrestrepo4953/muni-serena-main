"""Purifica datos huérfanos con catálogos de regularización y exporta un CSV masivo.

Uso:
    python manage.py purificar_datos
    python manage.py purificar_datos --aplicar --csv /home/ec2-user/backups/sgr_datos.csv

Sin --aplicar solo muestra el diagnóstico. Con --aplicar:
- crea ítems de meta de regularización para ítems de desempeño sin meta;
- asigna un responsable existente (delegado/coordinador/admin) a compromisos huérfanos;
- crea una unidad "Regularización / Sin unidad" para cartas sin unidad;
- crea una delegación inactiva "Regularización / Sin territorio" para evidencias huérfanas.
No elimina filas.
"""

import csv
import os
from datetime import datetime
from pathlib import Path

from django.contrib.auth import get_user_model
from django.db import transaction
from django.core.management.base import BaseCommand

from ActividadesApp.models import Actividad as ActividadApp
from agenda_colectiva.models import Compromiso
from atencion_social.models import CasoSocial
from atencionCiudadanaApp.models import AtencionCiudadana
from catalogosApp.models import Cargo, Unidad
from configurarMetasApp.models import ItemMeta, Periodo, periodo_vigente
from correspondenciaApp.models import Carta
from evidenciasApp.models import Evidencia
from ficha_desempeno.models import Funcionario, ItemDesempeno
from gestion_institucional.models import Delegacion
from rolCRUDApp.models import UserRole
from usuariosCRUDApp.models import usuario as UsuarioLegacy
from vecinosApp.models import JuntaVecinal, Vecino


User = get_user_model()
REGULARIZACION_META = 'Meta de regularización (importada)'
REGULARIZACION_UNIDAD = 'Regularización / Sin unidad'
REGULARIZACION_DELEGACION = 'Regularización / Sin territorio'


class Command(BaseCommand):
    help = 'Rellena datos huérfanos con catálogos de regularización y exporta CSV.'

    def add_arguments(self, parser):
        parser.add_argument('--aplicar', action='store_true', help='Aplica los cambios en una transacción.')
        parser.add_argument('--csv', default='', help='Ruta del CSV masivo de salida.')
        parser.add_argument(
            '--incluir-pii', action='store_true',
            help='Incluye RUT, correo, teléfono y dirección en el CSV (archivo 600).',
        )

    def handle(self, *args, **options):
        aplicar = options['aplicar']
        ruta_csv = options['csv'] or ''
        self.stdout.write('Purificación de datos SGR')
        self.stdout.write('=' * 52)
        self._diagnostico()

        if aplicar:
            with transaction.atomic():
                self._purificar_items()
                self._purificar_compromisos()
                self._purificar_cartas()
                self._purificar_evidencias()
            self.stdout.write('Cambios aplicados en una transacción.')
            self._diagnostico()
        else:
            self.stdout.write('Modo diagnóstico: usa --aplicar para guardar cambios.')

        if ruta_csv:
            self._exportar_csv(ruta_csv, incluir_pii=options['incluir_pii'])
        self.stdout.write('=' * 52)
        self.stdout.write('Purificación finalizada.')

    def _periodo(self):
        return periodo_vigente() or Periodo.objects.order_by('id').first()

    def _diagnostico(self):
        self.stdout.write(f'Ítems de desempeño sin meta: {ItemDesempeno.objects.filter(item_meta__isnull=True).count()}')
        self.stdout.write(f'Compromisos sin responsable: {Compromiso.objects.filter(responsable__isnull=True).count()}')
        self.stdout.write(f'Cartas sin unidad: {Carta.objects.filter(unidad__isnull=True).count()}')
        self.stdout.write(f'Evidencias sin delegación: {Evidencia.objects.filter(delegacion__isnull=True).count()}')
        self.stdout.write(f'Cargos: {Cargo.objects.count()} | Funcionarios sin cargo_ref: {Funcionario.objects.filter(cargo_ref__isnull=True).count()}')
        self.stdout.write(f'Actividades APP con ítem sin meta: {ActividadApp.objects.filter(item__item_meta__isnull=True).count()}')

    def _purificar_items(self):
        periodo = self._periodo()
        if periodo is None:
            self.stdout.write('  No hay períodos; no se pueden crear metas de regularización.')
            return
        nombres = (
            ItemDesempeno.objects.filter(item_meta__isnull=True)
            .values_list('nombre', flat=True)
            .distinct()
        )
        creados = 0
        vinculados = 0
        for nombre in nombres:
            nombre = (nombre or '').strip()
            if not nombre:
                continue
            item_meta, creado = ItemMeta.objects.get_or_create(
                periodo=periodo,
                nombre=nombre,
                defaults={
                    'descripcion': 'Ítem creado automáticamente para vincular datos históricos sin meta.',
                    'meta': 1,
                    'ponderacion': 0,
                    'estado': True,
                },
            )
            creados += int(creado)
            vinculados += ItemDesempeno.objects.filter(
                item_meta__isnull=True, nombre=nombre,
            ).update(item_meta=item_meta)
        self.stdout.write(f'  Metas de regularización creadas: {creados}; ítems vinculados: {vinculados}')

    def _responsable_para(self, territorio_id):
        if territorio_id:
            delegacion = Delegacion.objects.filter(pk=territorio_id).select_related('delegado').first()
            if delegacion and delegacion.delegado_id:
                return delegacion.delegado
            candidato = (
                User.objects.filter(
                    is_active=True,
                    security_profile__delegacion_id=territorio_id,
                    asignaciones_roles__rol__estado=True,
                    asignaciones_roles__rol__nombre__in=['Delegado', 'Coordinador', 'Administrador'],
                )
                .order_by('id')
                .first()
            )
            if candidato:
                return candidato
        return User.objects.filter(is_superuser=True, is_active=True).order_by('id').first()

    def _purificar_compromisos(self):
        pendientes = list(
            Compromiso.objects.filter(responsable__isnull=True)
            .values_list('pk', 'territorio_id')
        )
        asignados = 0
        for compromiso_id, territorio_id in pendientes:
            responsable = self._responsable_para(territorio_id)
            if responsable is None:
                responsable, _ = User.objects.get_or_create(
                    username='regularizacion_sgr',
                    defaults={
                        'email': 'regularizacion@sgr.local',
                        'first_name': 'Regularización',
                        'last_name': 'SGR',
                        'is_active': False,
                    },
                )
            Compromiso.objects.filter(pk=compromiso_id).update(responsable=responsable)
            asignados += 1
        self.stdout.write(f'  Compromisos con responsable asignado: {asignados}')

    def _purificar_cartas(self):
        unidad, _ = Unidad.objects.get_or_create(
            nombre=REGULARIZACION_UNIDAD,
            defaults={
                'descripcion': 'Unidad creada para cartas históricas sin unidad de destino.',
                'estado': False,
            },
        )
        actualizadas = Carta.objects.filter(unidad__isnull=True).update(unidad=unidad)
        self.stdout.write(f'  Cartas con unidad de regularización: {actualizadas}')

    def _purificar_evidencias(self):
        delegacion, _ = Delegacion.objects.get_or_create(
            nombre=REGULARIZACION_DELEGACION,
            defaults={
                'encargado': 'Regularización',
                'direccion': 'Sin dirección registrada',
                'tipo': Delegacion.TIPO_URBANA,
                'activo': False,
            },
        )
        actualizadas = Evidencia.objects.filter(delegacion__isnull=True).update(delegacion=delegacion)
        self.stdout.write(f'  Evidencias con delegación de regularización: {actualizadas}')

    def _pii(self, incluir, rut='', correo='', telefono='', direccion=''):
        if not incluir:
            return ['', '', '', '']
        return [rut or '', correo or '', telefono or '', direccion or '']

    def _exportar_csv(self, ruta, incluir_pii=False):
        destino = Path(ruta).expanduser()
        destino.parent.mkdir(parents=True, exist_ok=True)
        filas = 0
        with destino.open('w', encoding='utf-8-sig', newline='') as archivo:
            writer = csv.writer(archivo, delimiter=';')
            writer.writerow([
                'tipo', 'id', 'nombre', 'referencia_1', 'referencia_2',
                'referencia_3', 'estado', 'rut', 'correo', 'telefono',
                'direccion', 'detalle',
            ])

            def fila(tipo, pk, nombre, ref1='', ref2='', ref3='', estado='', detalle='',
                     rut='', correo='', telefono='', direccion=''):
                nonlocal filas
                writer.writerow([
                    tipo, pk, nombre, ref1, ref2, ref3, estado,
                    *self._pii(incluir_pii, rut, correo, telefono, direccion),
                    detalle,
                ])
                filas += 1

            for cargo in Cargo.objects.select_related('unidad').all():
                fila('cargo', cargo.pk, cargo.nombre, cargo.unidad.nombre if cargo.unidad_id else '',
                     '', '', 'Activo' if cargo.estado else 'Inactivo', cargo.codigo)

            for periodo in Periodo.objects.prefetch_related('delegaciones').all():
                fila('periodo', periodo.pk, periodo.nombre,
                     ', '.join(delegacion.nombre for delegacion in periodo.delegaciones.all()),
                     '', '', periodo.estado, '')

            for item_meta in ItemMeta.objects.select_related('periodo').all():
                fila('item_meta', item_meta.pk, item_meta.nombre, item_meta.periodo.nombre,
                     str(item_meta.meta), str(item_meta.ponderacion),
                     'Activo' if item_meta.estado else 'Inactivo', item_meta.codigo)

            for funcionario in Funcionario.objects.select_related(
                'cargo_ref', 'delegacion', 'cuenta__security_profile',
            ).all():
                cuenta = funcionario.cuenta
                perfil = getattr(cuenta, 'security_profile', None) if cuenta else None
                fila(
                    'funcionario', funcionario.pk, funcionario.nombre,
                    funcionario.cargo_ref.nombre if funcionario.cargo_ref_id else funcionario.cargo,
                    funcionario.delegacion.nombre if funcionario.delegacion_id else '',
                    cuenta.get_username() if cuenta else '', 'Activo', '',
                    rut=perfil.rut if perfil else '',
                    correo=cuenta.email if cuenta else '',
                )

            for item in ItemDesempeno.objects.select_related('funcionario', 'item_meta').all():
                fila('item_desempeno', item.pk, item.nombre, item.funcionario.nombre,
                     item.item_meta.nombre if item.item_meta_id else '', str(item.avance),
                     'Activo', f'meta={item.meta};ponderador={item.ponderador}')

            for compromiso in Compromiso.objects.select_related('territorio', 'responsable').all():
                fila('compromiso', compromiso.pk, compromiso.vecino,
                     compromiso.territorio.nombre if compromiso.territorio_id else '',
                     compromiso.responsable.get_username() if compromiso.responsable_id else '',
                     str(compromiso.fecha_compromiso), compromiso.estado, '',
                     telefono=compromiso.telefono)

            for carta in Carta.objects.select_related('territorio', 'unidad').all():
                fila('carta', carta.pk, carta.remitente,
                     carta.unidad.nombre if carta.unidad_id else '',
                     carta.territorio.nombre if carta.territorio_id else '',
                     str(carta.fecha_recepcion), carta.estado, carta.codigo,
                     telefono=carta.fono_contacto)

            for evidencia in Evidencia.objects.select_related('delegacion', 'subido_por').all():
                fila('evidencia', evidencia.pk, evidencia.titulo,
                     evidencia.delegacion.nombre if evidencia.delegacion_id else '',
                     evidencia.subido_por.get_username() if evidencia.subido_por_id else '',
                     str(evidencia.fecha), evidencia.estado, evidencia.codigo,
                     correo=evidencia.subido_por.email if evidencia.subido_por_id else '')

            for vecino in Vecino.objects.select_related('territorio', 'junta_vecinal').all():
                fila('vecino', vecino.pk, vecino.nombre, vecino.territorio.nombre,
                     vecino.junta_vecinal.nombre if vecino.junta_vecinal_id else '',
                     vecino.tipo_gestion, 'Activo' if vecino.estado else 'Inactivo', '',
                     rut=vecino.rut, telefono=vecino.telefono, direccion=vecino.direccion)

            for caso in CasoSocial.objects.select_related('delegacion', 'creado_por').all():
                fila('caso_social', caso.pk, caso.nombre_vecino,
                     caso.delegacion.nombre if caso.delegacion_id else '',
                     caso.creado_por.get_username() if caso.creado_por_id else '',
                     str(caso.creado_en.date()), 'Activo', '',
                     rut=caso.rut_vecino, telefono=caso.telefono,
                     direccion=caso.direccion,
                     correo=caso.creado_por.email if caso.creado_por_id else '')

            for junta in JuntaVecinal.objects.select_related('territorio').all():
                fila('junta_vecinal', junta.pk, junta.nombre, junta.territorio.nombre,
                     junta.presidente, str(junta.socios_activos or ''),
                     'Activa' if junta.activa else 'Inactiva', junta.numero_personalidad_juridica,
                     telefono=junta.telefono, direccion=junta.direccion)

            for cuenta in User.objects.select_related('security_profile').prefetch_related(
                'asignaciones_roles__rol',
            ).all():
                perfil = getattr(cuenta, 'security_profile', None)
                roles = ', '.join(
                    asignacion.rol.nombre
                    for asignacion in cuenta.asignaciones_roles.all()
                    if asignacion.rol.estado
                )
                fila('cuenta', cuenta.pk, cuenta.get_full_name() or cuenta.get_username(),
                     cuenta.get_username(), roles, '', 'Activo' if cuenta.is_active else 'Inactivo',
                     'Superusuario' if cuenta.is_superuser else '',
                     rut=perfil.rut if perfil else '', correo=cuenta.email)

            for legado in UsuarioLegacy.objects.select_related('delegacion', 'roles').all():
                fila('usuario_legacy', legado.pk,
                     f'{legado.nombres} {legado.apellido_paterno} {legado.apellido_materno}',
                     legado.delegacion.nombre if legado.delegacion_id else '',
                     legado.roles.nombre if legado.roles_id else '', '',
                     'Activo' if legado.estado_cuenta else 'Inactivo', '',
                     correo=legado.correo, telefono=legado.telefono)

            for atencion in AtencionCiudadana.objects.select_related(
                'delegacion', 'usuario_responsable',
            ).all():
                fila('atencion_ciudadana', atencion.pk, atencion.solicitante,
                     atencion.delegacion.nombre, atencion.tipo.nombre,
                     atencion.subatencion.nombre, 'Registrada',
                     atencion.usuario_responsable.get_username(),
                     correo=atencion.usuario_responsable.email)

        os.chmod(destino, 0o600)
        self.stdout.write(f'CSV generado: {destino} ({filas} filas, PII={"sí" if incluir_pii else "no"})')
