from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render

from auditoriaApp.services import registrar_evento
from configurarMetasApp.models import ItemMeta, Periodo
from gestion_institucional.models import Delegacion
from rolCRUDApp.decorators import capability_required, role_permission_required
from .forms import ProgramacionGlobalForm
from .models import InstanciaProgramacion, ProgramacionPeriodo

ITEMS_BASE = [
    'Cumplimiento de compromisos',
    'Ejecución de actividades planificadas',
    'Reuniones con juntas de vecinos',
    'Ingreso de cartas al tubo',
    'Tareas administrativas',
]


def _crear_items_iniciales(periodo, fuente=None):
	"""Copia los ítems de un período anterior o crea la base ponderada al 100%."""
	if fuente is not None:
		for item in fuente.items.filter(estado=True).order_by('pk'):
			nuevo = ItemMeta.objects.create(
				periodo=periodo,
				nombre=item.nombre,
				descripcion=item.descripcion,
				meta=item.meta,
				ponderacion=item.ponderacion,
				estado=True,
			)
			nuevo.roles.set(item.roles.all())
		if periodo.items.exists():
			return
	for nombre in ITEMS_BASE:
		ItemMeta.objects.create(
			periodo=periodo,
			nombre=nombre,
			descripcion='Ítem base creado junto con la programación del período.',
			meta=1,
			ponderacion=20,
			estado=True,
		)


def _lista_programaciones_globales():
	total_delegaciones = Delegacion.objects.count()
	programaciones = list(
		ProgramacionPeriodo.objects.select_related(
			'periodo', 'instancia', 'delegacion',
		).order_by(
			'instancia_id', 'delegacion__nombre', 'pk',
		)
	)
	instancias_por_periodo = {}
	por_instancia = {}
	for programacion in programaciones:
		instancias_por_periodo.setdefault(programacion.periodo_id, set()).add(
			programacion.instancia_id,
		)
		por_instancia.setdefault(programacion.instancia_id, []).append(programacion)

	estados_orden = {
		ProgramacionPeriodo.ESTADO_CERRADO: 0,
		ProgramacionPeriodo.ESTADO_CANCELADO: 1,
		ProgramacionPeriodo.ESTADO_ACTIVO: 2,
		ProgramacionPeriodo.ESTADO_PROGRAMADO: 3,
	}
	lista = []
	inconsistencias = []
	for filas_instancia in por_instancia.values():
		variantes = {}
		for programacion in filas_instancia:
			fecha_inicio = programacion.inicio_real or programacion.fecha_inicio
			fecha_fin = (
				programacion.cierre_real
				if (
					programacion.estado == ProgramacionPeriodo.ESTADO_CERRADO
					and programacion.cierre_real
				)
				else programacion.fecha_fin
			)
			clave = (programacion.estado, fecha_inicio, fecha_fin)
			variantes.setdefault(clave, []).append(programacion)

		inconsistente = (
			len(variantes) > 1 or len(filas_instancia) != total_delegaciones
		)
		instancia = filas_instancia[0].instancia
		if inconsistente:
			nombre = instancia.periodo.nombre
			if len(instancias_por_periodo[instancia.periodo_id]) > 1:
				nombre = f'{nombre} · instancia {instancia.numero}'
			inconsistencias.append(nombre)

		for indice, ((estado, fecha_inicio, fecha_fin), filas) in enumerate(variantes.items(), start=1):
			lista.append({
				'periodo': filas[0].periodo,
				'instancia': instancia,
				'mostrar_numero_instancia': len(
					instancias_por_periodo[instancia.periodo_id],
				) > 1,
				'estado': estado,
				'estado_label': filas[0].get_estado_display(),
				'fecha_inicio': fecha_inicio,
				'fecha_fin': fecha_fin,
				'delegaciones': [fila.delegacion for fila in filas],
				'cantidad_delegaciones': len(filas),
				'total_delegaciones': total_delegaciones,
				'inconsistente': inconsistente,
				'variante': indice,
				'total_variantes': len(variantes),
			})

	lista.sort(key=lambda fila: (
		fila['fecha_inicio'],
		fila['fecha_fin'],
		fila['periodo'].nombre.casefold(),
		estados_orden.get(fila['estado'], 99),
		fila['delegaciones'][0].nombre.casefold(),
	))
	return lista, inconsistencias


@capability_required('abrir_periodos')
@role_permission_required('metas.edit')
def programacion_individual_deprecada(request, *args, **kwargs):
	messages.info(request, 'La programación de períodos ahora se realiza de forma general.')
	return redirect('programacion_global')


@capability_required('abrir_periodos')
@role_permission_required('metas.edit')
def programacion_global(request):
	form = ProgramacionGlobalForm(request.POST or None)
	if request.method == 'POST' and form.is_valid():
		periodo_seleccionado = form.cleaned_data.get('periodo')
		inicio = form.cleaned_data['fecha_inicio']
		fin = form.cleaned_data['fecha_fin']
		creadas = 0
		hay_conflicto = False

		with transaction.atomic():
			if periodo_seleccionado is None:
				periodo = Periodo.objects.create(
					nombre=form.cleaned_data['nuevo_periodo_nombre'].strip(),
					estado=Periodo.ESTADO_INACTIVO,
					fecha_inicio=inicio,
					fecha_fin=fin,
					umbral_minimo_cumplimiento=form.cleaned_data.get('umbral_minimo_cumplimiento') or 80,
					maximo_computable=form.cleaned_data.get('maximo_computable') or 150,
					semaforo_verde=form.cleaned_data.get('semaforo_verde') or 80,
					semaforo_ambar=form.cleaned_data.get('semaforo_ambar') or 60,
				)
				_crear_items_iniciales(periodo, form.cleaned_data.get('clonar_items_de'))
				registrar_evento(
					'Período creado desde programación', request=request,
					identificador_objetivo=str(periodo.pk), valor_nuevo=periodo.nombre,
				)
			else:
				periodo = Periodo.objects.select_for_update().get(pk=periodo_seleccionado.pk)
			delegaciones = list(Delegacion.objects.select_for_update().order_by('pk'))
			programaciones = list(
				ProgramacionPeriodo.objects.select_for_update()
				.filter(delegacion_id__in=[delegacion.pk for delegacion in delegaciones])
				.select_related('periodo', 'delegacion')
				.order_by('delegacion_id', 'orden', 'pk')
			)
			por_delegacion = {}
			for programacion in programaciones:
				por_delegacion.setdefault(programacion.delegacion_id, []).append(programacion)

			for delegacion in delegaciones:
				for otra in por_delegacion.get(delegacion.pk, []):
					if otra.estado not in (
						ProgramacionPeriodo.ESTADO_PROGRAMADO,
						ProgramacionPeriodo.ESTADO_ACTIVO,
					):
						continue
					if otra.fecha_inicio <= fin and otra.fecha_fin >= inicio:
						hay_conflicto = True
						break

			if not delegaciones:
				form.add_error(None, 'No hay delegaciones registradas para programar.')
			elif hay_conflicto:
				form.add_error(
					None,
					'No es posible programar el período porque sus fechas se superponen '
					'con otro período. No se aplicaron cambios.',
				)
			else:
				periodo.delegaciones.set([delegacion.pk for delegacion in delegaciones])
				ultimo_numero = InstanciaProgramacion.objects.filter(
					periodo=periodo,
				).order_by('-numero').values_list('numero', flat=True).first() or 0
				instancia = InstanciaProgramacion.objects.create(
					periodo=periodo,
					numero=ultimo_numero + 1,
					creado_por=request.user,
				)
				for delegacion in delegaciones:
					orden = max(
						(programacion.orden for programacion in por_delegacion.get(delegacion.pk, [])),
						default=0,
					) + 1
					ProgramacionPeriodo.objects.create(
						periodo=periodo,
						instancia=instancia,
						delegacion=delegacion,
						fecha_inicio=inicio,
						fecha_fin=fin,
						orden=orden,
						estado=ProgramacionPeriodo.ESTADO_PROGRAMADO,
						creado_por=request.user,
					)
					creadas += 1

		if not form.errors:
			registrar_evento(
				'Programación general de período',
				request=request,
				identificador_objetivo=str(periodo.pk),
				valor_nuevo=(
					f'{periodo.nombre} · instancia {instancia.numero} · {inicio}–{fin} · '
					f'{creadas} programaciones técnicas creadas'
				),
			)
			messages.success(
				request,
				f'Instancia {instancia.numero} de «{periodo.nombre}» programada para '
				f'todas las delegaciones ({creadas} vinculaciones técnicas).',
			)
			return redirect('programacion_global')

	programaciones_timeline, inconsistencias_programacion = _lista_programaciones_globales()
	delegaciones_activas = Delegacion.objects.filter(activo=True).order_by('nombre')
	return render(request, 'gestorPeriodosApp/programacion_global.html', {
		'form': form,
		'delegaciones_activas': delegaciones_activas,
		'total_delegaciones': Delegacion.objects.count(),
		'programaciones_timeline': programaciones_timeline,
		'inconsistencias_programacion': inconsistencias_programacion,
	})
