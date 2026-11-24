from unicodedata import normalize

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from configurarMetasApp.models import Periodo
from .models import ProgramacionPeriodo


def normalizar_nombre_item(nombre):
	return ' '.join(normalize('NFKC', nombre or '').casefold().split())


def periodo_con_programacion(programacion):
	periodo = programacion.periodo
	periodo.programacion = programacion
	periodo.fecha_inicio = programacion.inicio_real or programacion.fecha_inicio
	periodo.fecha_fin = (
		programacion.cierre_real
		if programacion.estado == ProgramacionPeriodo.ESTADO_CERRADO and programacion.cierre_real
		else programacion.fecha_fin
	)
	periodo.estado = {
		ProgramacionPeriodo.ESTADO_PROGRAMADO: Periodo.ESTADO_INACTIVO,
		ProgramacionPeriodo.ESTADO_ACTIVO: Periodo.ESTADO_ACTIVO,
		ProgramacionPeriodo.ESTADO_CERRADO: Periodo.ESTADO_CERRADO,
	}.get(programacion.estado, Periodo.ESTADO_INACTIVO)
	periodo.fecha_cierre = programacion.cierre_real
	return periodo


def _roles_funcionario(funcionario):
	if not funcionario.cuenta_id:
		return set()
	return set(
		funcionario.cuenta.asignaciones_roles.filter(rol__estado=True)
		.values_list('rol_id', flat=True)
	)


def _items_del_periodo_para_roles(periodo, roles_ids):
	if not roles_ids:
		return []
	return list(
		periodo.items.filter(estado=True, roles__pk__in=roles_ids)
		.distinct().prefetch_related('roles')
	)


def _meta_origen(item_desempeno):
	actual = item_desempeno
	while actual is not None:
		if actual.item_meta_id:
			return actual.item_meta
		actual = actual.heredado_de
	return None


@transaction.atomic
def sincronizar_items_programacion(
	programacion, funcionario_id=None, normalizar_ponderadores=True,
):
	"""Sincroniza las metas definidas con las fichas del ámbito programado."""
	from ficha_desempeno.models import Funcionario, ItemDesempeno
	from ficha_desempeno.services import normalizar_ponderadores_programacion

	programacion = ProgramacionPeriodo.objects.select_related('periodo', 'delegacion').get(
		pk=programacion.pk,
	)
	creados = 0
	funcionarios = Funcionario.objects.filter(
		delegacion_id=programacion.delegacion_id,
	).select_related('cuenta')
	if funcionario_id is not None:
		funcionarios = funcionarios.filter(pk=funcionario_id)
	for funcionario in funcionarios:
		roles_ids = _roles_funcionario(funcionario)
		metas = _items_del_periodo_para_roles(programacion.periodo, roles_ids)
		metas_por_id = {meta.pk: meta for meta in metas}
		existentes = {
			item.item_meta_id: item
			for item in ItemDesempeno.objects.filter(
				funcionario=funcionario,
				programacion=programacion,
				item_meta__periodo=programacion.periodo,
			).select_related('item_meta')
		}
		for meta in metas:
			desempeno = existentes.get(meta.pk)
			if desempeno is None:
				ItemDesempeno.objects.create(
					funcionario=funcionario,
					item_meta=meta,
					programacion=programacion,
					nombre=meta.nombre,
					meta=meta.meta,
					ponderador=meta.ponderacion,
					estado=True,
				)
				creados += 1
				continue
			cambios = {}
			for campo, valor in {
				'nombre': meta.nombre,
				'meta': meta.meta,
				'ponderador': meta.ponderacion,
				'estado': True,
			}.items():
				if getattr(desempeno, campo) != valor:
					setattr(desempeno, campo, valor)
					cambios[campo] = valor
			if cambios:
				desempeno.save(update_fields=list(cambios))

		for item in ItemDesempeno.objects.filter(
			funcionario=funcionario,
			programacion=programacion,
			estado=True,
			item_meta__periodo=programacion.periodo,
		).exclude(item_meta_id__in=metas_por_id):
			item.estado = False
			item.save(update_fields=['estado'])
		if normalizar_ponderadores:
			normalizar_ponderadores_programacion(programacion, funcionario_id=funcionario.pk)
	return creados


def _transferir_pendientes(origen, destino):
	from ActividadesApp.models import Actividad
	from ficha_desempeno.models import ItemDesempeno, ItemDesempenoSnapshot

	traspasados = 0
	funcionarios_afectados = set()
	items_origen = ItemDesempeno.objects.filter(programacion=origen)
	if origen.estado == ProgramacionPeriodo.ESTADO_ACTIVO:
		items_origen = items_origen.filter(estado=True)
	else:
		items_origen = items_origen.filter(
			pk__in=ItemDesempenoSnapshot.objects.filter(
				snapshot__programacion=origen,
				activo=True,
				item_origen__isnull=False,
			).values('item_origen_id')
		)
		if not ItemDesempenoSnapshot.objects.filter(snapshot__programacion=origen).exists():
			items_origen = ItemDesempeno.objects.filter(programacion=origen)
	items_origen = items_origen.select_related(
		'funcionario', 'item_meta', 'heredado_de__item_meta', 'funcionario__cuenta',
	)
	for anterior in items_origen:
		meta_origen = _meta_origen(anterior)
		if meta_origen is None or anterior.meta is None or anterior.avance >= anterior.meta:
			continue
		roles_funcionario = _roles_funcionario(anterior.funcionario)
		roles_origen = set(meta_origen.roles.values_list('pk', flat=True))
		if not roles_origen.intersection(roles_funcionario):
			continue
		metas_nuevas = _items_del_periodo_para_roles(destino.periodo, roles_funcionario)
		coincidencias = [
			meta for meta in metas_nuevas
			if normalizar_nombre_item(meta.nombre) == normalizar_nombre_item(anterior.nombre)
			and set(meta.roles.values_list('pk', flat=True)) == roles_origen
		]
		if len(coincidencias) > 1:
			raise ValidationError(
				f'No se puede traspasar «{anterior.nombre}»: el período nuevo tiene '
				'más de un ítem con el mismo nombre y los mismos roles.'
			)

		desempeno_nuevo = ItemDesempeno.objects.select_for_update().filter(
			funcionario=anterior.funcionario,
			programacion=destino,
			heredado_de=anterior,
		).first()
		nuevo_traspaso = desempeno_nuevo is None
		if desempeno_nuevo is None and coincidencias:
			desempeno_nuevo = ItemDesempeno.objects.select_for_update().filter(
				funcionario=anterior.funcionario,
				programacion=destino,
				item_meta=coincidencias[0],
			).first()
			if desempeno_nuevo is None:
				raise ValidationError(
					f'No se encontró la ficha del ítem repetido «{anterior.nombre}» '
					'para el período nuevo.'
				)
			if desempeno_nuevo.heredado_de_id not in (None, anterior.pk):
				raise ValidationError(
					f'El ítem nuevo «{anterior.nombre}» ya hereda avance de otro registro.'
				)
			desempeno_nuevo.avance = anterior.avance
			desempeno_nuevo.heredado_de = anterior
			desempeno_nuevo.save(update_fields=['avance', 'heredado_de'])
		elif desempeno_nuevo is None:
			desempeno_nuevo = ItemDesempeno.objects.create(
				funcionario=anterior.funcionario,
				item_meta=None,
				programacion=destino,
				heredado_de=anterior,
				nombre=anterior.nombre,
				meta=anterior.meta,
				avance=anterior.avance,
				ponderador=anterior.ponderador,
				estado=True,
			)

		Actividad.objects.filter(item=anterior).exclude(
			estado__in=(Actividad.ESTADO_APROBADA, Actividad.ESTADO_RECHAZADA),
		).update(item=desempeno_nuevo)
		if nuevo_traspaso:
			traspasados += 1
			funcionarios_afectados.add(anterior.funcionario_id)
	return traspasados, funcionarios_afectados


def _auditar_transicion(programacion, evento, user=None, motivo=''):
	from auditoriaApp.services import registrar_evento

	registrar_evento(
		evento,
		user=user,
		identificador_objetivo=str(programacion.pk),
		valor_nuevo=f'{programacion.periodo.nombre} · {programacion.delegacion.nombre} {motivo}'.strip(),
	)


@transaction.atomic
def cerrar_programacion(programacion, fecha=None, user=None):
	from ficha_desempeno.models import ItemDesempeno
	from ficha_desempeno.services import crear_snapshots_cierre

	programacion = ProgramacionPeriodo.objects.select_for_update().select_related(
		'periodo', 'delegacion',
	).get(pk=programacion.pk)
	if programacion.estado in (
		ProgramacionPeriodo.ESTADO_CERRADO,
		ProgramacionPeriodo.ESTADO_CANCELADO,
	):
		return False
	fecha_cierre = fecha or timezone.localdate()
	crear_snapshots_cierre(programacion, fecha_cierre)
	programacion.estado = ProgramacionPeriodo.ESTADO_CERRADO
	programacion.cierre_real = fecha_cierre
	programacion.save(update_fields=['estado', 'cierre_real', 'actualizado_en'])
	ItemDesempeno.objects.filter(programacion=programacion, estado=True).update(estado=False)
	from configurarMetasApp.models import Periodo

	queda_activa = ProgramacionPeriodo.objects.filter(
		periodo_id=programacion.periodo_id,
		estado=ProgramacionPeriodo.ESTADO_ACTIVO,
	).exclude(pk=programacion.pk).exists()
	if not queda_activa:
		Periodo.objects.filter(pk=programacion.periodo_id).update(
			estado=Periodo.ESTADO_CERRADO,
			fecha_cierre=fecha_cierre,
		)
	_auditar_transicion(programacion, 'Programación de período cerrada', user=user)
	return True


@transaction.atomic
def cancelar_programacion(programacion, user=None):
	from ficha_desempeno.models import ItemDesempeno

	programacion = ProgramacionPeriodo.objects.select_for_update().select_related(
		'periodo', 'delegacion',
	).get(pk=programacion.pk)
	if programacion.estado == ProgramacionPeriodo.ESTADO_CANCELADO:
		return False
	if programacion.estado != ProgramacionPeriodo.ESTADO_PROGRAMADO:
		raise ValidationError('Solo se puede cancelar una programación que aún no ha comenzado.')
	programacion.estado = ProgramacionPeriodo.ESTADO_CANCELADO
	programacion.save(update_fields=['estado', 'actualizado_en'])
	ItemDesempeno.objects.filter(programacion=programacion, estado=True).update(estado=False)
	_auditar_transicion(programacion, 'Programación de período cancelada', user=user)
	return True


@transaction.atomic
def iniciar_programacion(programacion, fecha=None, user=None, motivo=''):
	"""Activa una programación y transfiere metas pendientes una sola vez."""
	from gestion_institucional.models import Delegacion

	programacion = ProgramacionPeriodo.objects.select_for_update().select_related(
		'periodo', 'delegacion',
	).get(pk=programacion.pk)
	if programacion.estado in (
		ProgramacionPeriodo.ESTADO_CERRADO,
		ProgramacionPeriodo.ESTADO_CANCELADO,
	):
		raise ValidationError('No se puede iniciar un período cerrado o cancelado.')
	if programacion.estado == ProgramacionPeriodo.ESTADO_ACTIVO:
		return 0

	fecha = fecha or timezone.localdate()
	Delegacion.objects.select_for_update().get(pk=programacion.delegacion_id)
	anteriores_programados = ProgramacionPeriodo.objects.filter(
		delegacion=programacion.delegacion,
		estado=ProgramacionPeriodo.ESTADO_PROGRAMADO,
		fecha_inicio__lt=programacion.fecha_inicio,
	).exclude(pk=programacion.pk)
	if anteriores_programados.exists():
		raise ValidationError('Resuelve primero la programación anterior de esta delegación.')
	activa = ProgramacionPeriodo.objects.select_for_update().filter(
		delegacion=programacion.delegacion,
		estado=ProgramacionPeriodo.ESTADO_ACTIVO,
	).exclude(pk=programacion.pk).first()
	if activa is None:
		activa = ProgramacionPeriodo.objects.select_for_update().filter(
			delegacion=programacion.delegacion,
			estado=ProgramacionPeriodo.ESTADO_CERRADO,
			fecha_inicio__lt=programacion.fecha_inicio,
		).exclude(pk=programacion.pk).order_by('-fecha_fin', '-orden', '-pk').first()
	sincronizar_items_programacion(programacion, normalizar_ponderadores=False)
	traspasados = 0
	if activa:
		traspasados = _transferir_pendientes(activa, programacion)
		cerrar_programacion(activa, fecha=fecha, user=user)
		cantidad_traspasados, funcionarios_afectados = traspasados
		traspasados = cantidad_traspasados
		from ficha_desempeno.services import normalizar_ponderadores_programacion

		for funcionario_id in funcionarios_afectados:
			normalizar_ponderadores_programacion(
				programacion,
				funcionario_id=funcionario_id,
			)

	programacion.estado = ProgramacionPeriodo.ESTADO_ACTIVO
	programacion.inicio_real = fecha
	programacion.iniciado_antes = bool(programacion.fecha_inicio > fecha)
	programacion.iniciado_por = user
	programacion.motivo_inicio_anticipado = motivo.strip() if programacion.iniciado_antes else ''
	programacion.save(update_fields=[
		'estado', 'inicio_real', 'iniciado_antes', 'iniciado_por',
		'motivo_inicio_anticipado', 'actualizado_en',
	])
	if activa:
		from ficha_desempeno.models import ItemDesempeno

		ItemDesempeno.objects.filter(programacion=activa, estado=True).update(estado=False)
	from configurarMetasApp.models import Periodo

	Periodo.objects.filter(pk=programacion.periodo_id).update(
		estado=Periodo.ESTADO_ACTIVO,
		fecha_inicio=programacion.fecha_inicio,
		fecha_fin=programacion.fecha_fin,
	)
	_auditar_transicion(
		programacion,
		'Programación de período iniciada',
		user=user,
		motivo=(
			f'(inicio anticipado: {programacion.motivo_inicio_anticipado})'
			if programacion.iniciado_antes else ''
		),
	)
	return traspasados


def procesar_programaciones(hoy=None):
	"""Procesa todas las delegaciones en una transacción global e idempotente."""
	hoy = hoy or timezone.localdate()
	activadas = 0
	cerradas = 0
	with transaction.atomic():
		from gestion_institucional.models import Delegacion

		delegacion_ids = list(
			Delegacion.objects.select_for_update().order_by('pk').values_list('pk', flat=True)
		)
		programaciones = list(
			ProgramacionPeriodo.objects.select_for_update()
			.filter(delegacion_id__in=delegacion_ids)
			.select_related('periodo', 'delegacion')
			.order_by('delegacion_id', 'fecha_inicio', 'orden', 'pk')
		)

		por_delegacion = {}
		for programacion in programaciones:
			if programacion.estado in (
				ProgramacionPeriodo.ESTADO_CERRADO,
				ProgramacionPeriodo.ESTADO_CANCELADO,
			):
				continue
			por_delegacion.setdefault(programacion.delegacion_id, []).append(programacion)

		delegaciones_con_conflicto = set()
		for delegacion_id, filas in por_delegacion.items():
			ultimo_termino = None
			for programacion in filas:
				if ultimo_termino is not None and programacion.fecha_inicio <= ultimo_termino:
					delegaciones_con_conflicto.add(delegacion_id)
					break
				ultimo_termino = max(
					ultimo_termino or programacion.fecha_fin,
					programacion.fecha_fin,
				)
		if delegaciones_con_conflicto:
			return {
				'activadas': 0,
				'cerradas': 0,
				'conflictos': len(delegaciones_con_conflicto),
			}

		for programacion in programaciones:
			if (
				programacion.estado == ProgramacionPeriodo.ESTADO_ACTIVO
				and programacion.fecha_fin < hoy
			):
				if cerrar_programacion(programacion, fecha=programacion.fecha_fin):
					cerradas += 1
				continue
			if (
				programacion.estado == ProgramacionPeriodo.ESTADO_PROGRAMADO
				and programacion.fecha_inicio <= hoy
			):
				iniciar_programacion(programacion, fecha=programacion.fecha_inicio)
				activadas += 1
				if programacion.fecha_fin < hoy:
					cerrar_programacion(programacion, fecha=programacion.fecha_fin)
					cerradas += 1
	return {'activadas': activadas, 'cerradas': cerradas, 'conflictos': 0}