from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from auditoriaApp.services import registrar_evento
from configurarMetasApp.models import ItemMeta, Periodo
from configurarMetasApp.views import editar_periodo, item_formset_factory
from gestion_institucional.models import Delegacion
from rolCRUDApp.decorators import (
	capability_required, role_permission_required, user_has_capability, user_has_role_permission,
)
from .forms import ProgramacionGlobalForm
from .models import InstanciaProgramacion, ProgramacionPeriodo
from .services import validar_configuracion_inicio

def _copiar_items(periodo, fuente):
	if fuente is None:
		return
	for item in fuente.items.filter(estado=True).prefetch_related('roles'):
		nuevo = ItemMeta.objects.create(
			periodo=periodo, nombre=item.nombre, descripcion=item.descripcion,
			meta=item.meta, ponderacion=item.ponderacion, estado=True,
		)
		nuevo.roles.set(item.roles.all())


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
	configuracion_por_periodo = {}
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
			error_inicio = ''
			if estado == ProgramacionPeriodo.ESTADO_PROGRAMADO:
				periodo_id = instancia.periodo_id
				if periodo_id not in configuracion_por_periodo:
					try:
						validar_configuracion_inicio(instancia.periodo)
					except ValidationError as error:
						configuracion_por_periodo[periodo_id] = ' '.join(error.messages)
					else:
						configuracion_por_periodo[periodo_id] = ''
				error_inicio = configuracion_por_periodo[periodo_id]
			lista.append({
				'error_inicio': error_inicio,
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


@role_permission_required('metas.view')
def programacion_global(request):
	puede_editar = user_has_role_permission(request.user, 'metas.edit') and user_has_capability(request.user, 'abrir_periodos')
	if request.method == 'POST' and not puede_editar:
		raise PermissionDenied
	form = ProgramacionGlobalForm(request.POST or None)
	item_formset = item_formset_factory(extra=0)(request.POST if request.POST.get('form-TOTAL_FORMS') is not None else None)
	if request.method == 'POST' and form.is_valid() and (not item_formset.is_bound or item_formset.is_valid()):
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
					umbral_minimo_cumplimiento=form.cleaned_data['umbral_minimo_cumplimiento'],
					maximo_computable=form.cleaned_data['maximo_computable'],
					semaforo_verde=form.cleaned_data['semaforo_verde'],
					semaforo_ambar=form.cleaned_data['semaforo_ambar'],
				)
				filas = [fila.cleaned_data for fila in item_formset
				         if fila.cleaned_data and not fila.cleaned_data.get('DELETE')] if item_formset.is_bound else []
				if filas:
					for datos in filas:
						item = ItemMeta.objects.create(periodo=periodo, **{
							campo: datos[campo] for campo in ('nombre', 'descripcion', 'meta', 'ponderacion', 'estado')
						})
						item.roles.set(datos['roles'])
				else:
					_copiar_items(periodo, form.cleaned_data.get('clonar_items_de'))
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

			if form.errors:
				transaction.set_rollback(True)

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
		'puede_editar': puede_editar,
		'item_formset': item_formset,
		'delegaciones_activas': delegaciones_activas,
		'total_delegaciones': Delegacion.objects.count(),
		'programaciones_timeline': programaciones_timeline,
		'inconsistencias_programacion': inconsistencias_programacion,
	})


@capability_required('abrir_periodos')
@role_permission_required('metas.edit')
@require_http_methods(['GET', 'POST'])
@transaction.atomic
def editar_programacion_global(request, programacion_id):
	list(Delegacion.objects.select_for_update().order_by('pk'))
	instancia = get_object_or_404(InstanciaProgramacion.objects.select_related('periodo'), pk=programacion_id)
	filas = list(instancia.programaciones.select_for_update().order_by('pk'))
	estados_editables = (ProgramacionPeriodo.ESTADO_PROGRAMADO, ProgramacionPeriodo.ESTADO_ACTIVO)
	if (not filas or any(fila.estado not in estados_editables for fila in filas)
			or len({(fila.estado, fila.fecha_inicio, fila.fecha_fin) for fila in filas}) != 1
			or InstanciaProgramacion.objects.filter(periodo=instancia.periodo).exclude(pk=instancia.pk).exists()):
		messages.error(request, 'Esta programación histórica o inconsistente no admite cambios globales.')
		return redirect('programacion_global')
	return editar_periodo(request, instancia.periodo_id, instancia_programada=instancia)
