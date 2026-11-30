from unicodedata import normalize

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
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


def _items_del_periodo_para_roles(periodo, roles_ids, delegacion_id=None):
	if not roles_ids:
		return []
	metas = periodo.items.filter(estado=True, roles__pk__in=roles_ids)
	locales = list(metas.filter(delegacion_id=delegacion_id).distinct()) if delegacion_id else []
	roles_locales = set()
	for meta in locales:
		roles_locales.update(meta.roles.values_list('pk', flat=True))
	comunes = metas.filter(delegacion__isnull=True, roles__pk__in=set(roles_ids) - roles_locales)
	return locales + list(comunes.distinct().prefetch_related('roles'))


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
		metas = _items_del_periodo_para_roles(programacion.periodo, roles_ids, programacion.delegacion_id)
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
				equivalentes = [
					item for item in existentes.values()
					if item.estado and item.item_meta_id not in metas_por_id
					and normalizar_nombre_item(item.nombre) == normalizar_nombre_item(meta.nombre)
				]
				if len(equivalentes) == 1:
					desempeno = equivalentes[0]
					existentes.pop(desempeno.item_meta_id)
					desempeno.item_meta = meta
					desempeno.save(update_fields=['item_meta'])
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
			valores = {
				'nombre': meta.nombre,
				'meta': meta.meta,
				'ponderador': meta.ponderacion,
				'estado': True,
			}
			if desempeno.heredado_de_id:
				valores.pop('meta')
				valores['ponderador'] = desempeno.heredado_de.ponderador
			for campo, valor in valores.items():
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
			# La normalización anterior no debe convertirse en el peso base al volver a sincronizar.
			for heredado in ItemDesempeno.objects.filter(
				funcionario=funcionario, programacion=programacion, item_meta__isnull=True,
				heredado_de__isnull=False, estado=True,
			).select_related('heredado_de'):
				if heredado.ponderador != heredado.heredado_de.ponderador:
					heredado.ponderador = heredado.heredado_de.ponderador
					heredado.save(update_fields=['ponderador'])
			normalizar_ponderadores_programacion(programacion, funcionario_id=funcionario.pk)
	return creados


def _transferir_pendientes(origen, destino):
	from ActividadesApp.models import Actividad
	from ficha_desempeno.models import ItemDesempeno, ItemDesempenoSnapshot

	historicos = {}
	traspasados = 0
	funcionarios_afectados = set()
	if origen.delegacion_id != destino.delegacion_id:
		return 0, set()
	items_origen = ItemDesempeno.objects.filter(
		programacion=origen, funcionario__delegacion_id=destino.delegacion_id,
	)
	if origen.estado == ProgramacionPeriodo.ESTADO_ACTIVO:
		items_origen = items_origen.filter(estado=True)
	else:
		snapshots = ItemDesempenoSnapshot.objects.filter(snapshot__programacion=origen)
		historicos = {item.item_origen_id: item for item in snapshots.filter(activo=True, item_origen__isnull=False)}
		if snapshots.exists():
			items_origen = items_origen.filter(pk__in=historicos)
	items_origen = items_origen.select_related(
		'funcionario', 'item_meta', 'heredado_de__item_meta', 'funcionario__cuenta',
	)
	for anterior in items_origen:
		meta_origen = _meta_origen(anterior)
		valores = historicos.get(anterior.pk, anterior)
		if (meta_origen is None or meta_origen.delegacion_id not in (None, origen.delegacion_id) or not valores.meta
				or valores.avance * 100 >= valores.meta * origen.periodo.umbral_minimo_cumplimiento):
			continue
		roles_funcionario = _roles_funcionario(anterior.funcionario)
		roles_origen = set(meta_origen.roles.values_list('pk', flat=True))
		if not roles_origen.intersection(roles_funcionario):
			continue
		metas_nuevas = _items_del_periodo_para_roles(destino.periodo, roles_funcionario, destino.delegacion_id)
		coincidencias = [
			meta for meta in metas_nuevas
			if normalizar_nombre_item(meta.nombre) == normalizar_nombre_item(anterior.nombre)
			and (len(roles_funcionario) == 1 or set(meta.roles.values_list('pk', flat=True)) == roles_origen)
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
			desempeno_nuevo.avance = int(valores.avance)
			desempeno_nuevo.meta = valores.meta
			desempeno_nuevo.ponderador = valores.ponderador
			desempeno_nuevo.heredado_de = anterior
			desempeno_nuevo.save(update_fields=['avance', 'meta', 'ponderador', 'heredado_de'])
		elif desempeno_nuevo is None:
			desempeno_nuevo = ItemDesempeno.objects.create(
				funcionario=anterior.funcionario,
				item_meta=None,
				programacion=destino,
				heredado_de=anterior,
				nombre=anterior.nombre,
				meta=valores.meta,
				avance=int(valores.avance),
				ponderador=valores.ponderador,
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


def validar_configuracion_inicio(periodo):
	periodo.full_clean(exclude=['delegaciones'])
	totales = {}
	identidades = set()
	for item in periodo.items.filter(estado=True).prefetch_related('roles'):
		item.clean()
		roles = [rol for rol in item.roles.all() if rol.estado]
		if not roles:
			raise ValidationError(f'El ítem «{item.nombre}» necesita un rol activo.')
		for rol in roles:
			clave = (item.delegacion_id, rol.pk, normalizar_nombre_item(item.nombre))
			if clave in identidades:
				raise ValidationError(f'El rol «{rol.nombre}» tiene ítems repetidos: «{item.nombre}».')
			identidades.add(clave)
			alcance = (item.delegacion_id, rol.pk)
			totales[alcance] = totales.get(alcance, 0) + item.ponderacion
	if not totales or any(total != 100 for total in totales.values()):
		raise ValidationError('Cada rol configurado debe tener ítems activos con ponderación total de 100%.')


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

	validar_configuracion_inicio(programacion.periodo)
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
	from agenda_colectiva.services import trasladar_compromisos

	trasladar_compromisos(programacion, activa)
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


def iniciar_instancia_si_corresponde(instancia, fecha_inicio, usuario):
	"""El llamador mantiene bloqueadas las delegaciones durante el guardado."""
	hoy = timezone.localdate()
	if fecha_inicio != hoy or ProgramacionPeriodo.objects.filter(
		estado=ProgramacionPeriodo.ESTADO_ACTIVO, delegacion__activo=True,
	).exists() or Periodo.objects.filter(estado=Periodo.ESTADO_ACTIVO, programaciones__isnull=True).exists():
		return False

	from gestion_institucional.models import Delegacion

	filas = list(instancia.programaciones.filter(delegacion__activo=True).order_by('delegacion_id'))
	if not filas:
		return False
	primera = filas[0]
	faltantes = set(Delegacion.objects.filter(activo=True).values_list('pk', flat=True)) - {fila.delegacion_id for fila in filas}
	for delegacion_id in sorted(faltantes):
		orden = ProgramacionPeriodo.objects.filter(delegacion_id=delegacion_id).order_by('-orden').values_list('orden', flat=True).first() or 0
		filas.append(ProgramacionPeriodo.objects.create(
			periodo=instancia.periodo, instancia=instancia, delegacion_id=delegacion_id,
			fecha_inicio=fecha_inicio, fecha_fin=primera.fecha_fin, orden=orden + 1, creado_por=usuario,
		))
	for programacion in filas:
		iniciar_programacion(programacion, fecha=hoy, user=usuario)
	return True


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
		habilitadas = list(Delegacion.objects.filter(pk__in=delegacion_ids, activo=True))
		delegacion_ids = {delegacion.pk for delegacion in habilitadas}
		for delegacion in habilitadas:
			extender_programaciones_a_delegacion(delegacion, hoy=hoy, solo_activas=True)
		programaciones = list(
			ProgramacionPeriodo.objects.select_for_update()
			.filter(Q(delegacion_id__in=delegacion_ids) | Q(estado=ProgramacionPeriodo.ESTADO_ACTIVO))
			.select_related('periodo', 'delegacion')
			.order_by('fecha_inicio', 'instancia_id', 'delegacion_id', 'pk')
		)

		por_delegacion = {}
		for programacion in programaciones:
			if not programacion.delegacion.activo or programacion.estado in (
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

		bloqueadas = set()
		# Una delegación agregada entre la programación y el inicio también queda cubierta.
		instancias = {}
		for fila in programaciones:
			if fila.delegacion.activo:
				instancias.setdefault(fila.instancia_id, []).append(fila)
		for filas in instancias.values():
			primera = next((fila for fila in filas if fila.estado == ProgramacionPeriodo.ESTADO_PROGRAMADO
			                and fila.fecha_inicio <= hoy), None)
			if primera is None:
				continue
			if any((fila.estado, fila.fecha_inicio, fila.fecha_fin) !=
			       (primera.estado, primera.fecha_inicio, primera.fecha_fin) for fila in filas):
				bloqueadas.add(primera.instancia_id)
				continue
			faltantes = set(delegacion_ids) - {fila.delegacion_id for fila in filas}
			if not faltantes:
				continue
			try:
				validar_configuracion_inicio(primera.periodo)
			except ValidationError:
				continue
			if any(otra.instancia_id != primera.instancia_id
			       and otra.fecha_inicio <= primera.fecha_fin and otra.fecha_fin >= primera.fecha_inicio
			       for pk in faltantes for otra in por_delegacion.get(pk, [])):
				bloqueadas.add(primera.instancia_id)
				continue
			for delegacion_id in sorted(faltantes):
				orden = max((fila.orden for fila in programaciones if fila.delegacion_id == delegacion_id), default=0)
				nueva = ProgramacionPeriodo.objects.create(
					periodo=primera.periodo, instancia_id=primera.instancia_id, delegacion_id=delegacion_id,
					fecha_inicio=primera.fecha_inicio, fecha_fin=primera.fecha_fin, orden=orden + 1,
					creado_por_id=primera.creado_por_id,
				)
				programaciones.append(nueva)
				por_delegacion.setdefault(delegacion_id, []).append(nueva)
			primera.periodo.delegaciones.add(*faltantes)
		programaciones.sort(key=lambda fila: (fila.fecha_inicio, fila.instancia_id, fila.delegacion_id))
		# Un borrador inválido bloquea el inicio global, pero no el cierre de un período anterior.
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
				if any(fila.instancia_id in bloqueadas and fila.fecha_inicio <= programacion.fecha_inicio
				       for fila in programaciones):
					continue
				try:
					validar_configuracion_inicio(programacion.periodo)
				except ValidationError:
					bloqueadas.add(programacion.instancia_id)
					continue
				iniciar_programacion(programacion, fecha=programacion.fecha_inicio)
				activadas += 1
				if programacion.fecha_fin < hoy:
					cerrar_programacion(programacion, fecha=programacion.fecha_fin)
					cerradas += 1
	resultado = {'activadas': activadas, 'cerradas': cerradas, 'conflictos': 0}
	if bloqueadas:
		resultado['borradores_bloqueados'] = len(bloqueadas)
	return resultado

def extender_programaciones_a_delegacion(delegacion, *, hoy=None, solo_activas=False):
	"""Reconcilia cobertura sin sobrescribir una programación que ya tiene avances."""
	if not delegacion.activo:
		return
	hoy = hoy or timezone.localdate()
	estados = [ProgramacionPeriodo.ESTADO_ACTIVO]
	if not solo_activas:
		estados.append(ProgramacionPeriodo.ESTADO_PROGRAMADO)
	programaciones = ProgramacionPeriodo.objects.select_for_update()
	origenes = list(programaciones.filter(estado__in=estados, fecha_fin__gte=hoy)
		.exclude(delegacion=delegacion).order_by('fecha_inicio', 'instancia_id', 'pk'))
	propias = programaciones.filter(delegacion=delegacion)
	orden = propias.order_by('-orden').values_list('orden', flat=True).first() or 0
	vistas = set()
	for origen in origenes:
		if origen.instancia_id in vistas:
			continue
		vistas.add(origen.instancia_id)
		programacion = propias.filter(instancia=origen.instancia).first()
		if propias.exclude(instancia=origen.instancia).filter(
			estado__in=estados, fecha_fin__gte=origen.fecha_inicio,
			fecha_inicio__lte=origen.fecha_fin,
		).exists():
			continue
		if programacion is None:
			orden += 1
			programacion = ProgramacionPeriodo.objects.create(
				delegacion=delegacion, instancia=origen.instancia, periodo=origen.periodo,
				fecha_inicio=origen.fecha_inicio, fecha_fin=origen.fecha_fin,
				orden=orden, creado_por=origen.creado_por,
			)
		origen.periodo.delegaciones.add(delegacion)
		if (origen.estado == ProgramacionPeriodo.ESTADO_ACTIVO
				and programacion.estado == ProgramacionPeriodo.ESTADO_PROGRAMADO):
			propias.filter(
				estado=ProgramacionPeriodo.ESTADO_PROGRAMADO, fecha_fin__lt=origen.fecha_inicio,
			).update(estado=ProgramacionPeriodo.ESTADO_CANCELADO)
			for vencida in propias.filter(estado=ProgramacionPeriodo.ESTADO_ACTIVO, fecha_fin__lt=origen.fecha_inicio):
				cerrar_programacion(vencida, fecha=vencida.fecha_fin)
			iniciar_programacion(programacion, fecha=origen.inicio_real or origen.fecha_inicio)
