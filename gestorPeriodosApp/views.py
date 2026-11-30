from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from auditoriaApp.services import registrar_evento
from configurarMetasApp.models import ItemMeta, Periodo
from configurarMetasApp.views import editar_periodo, item_formset_factory, validar_items_para_guardar
from gestion_institucional.models import Delegacion
from rolCRUDApp.decorators import (
	capability_required, role_permission_required, user_has_capability, user_has_role_permission,
)
from .forms import ProgramacionGlobalForm
from .models import InstanciaProgramacion, ProgramacionPeriodo
from .services import iniciar_instancia_si_corresponde, validar_configuracion_inicio

def _lista_programaciones_globales():
	total_delegaciones = Delegacion.objects.filter(activo=True).count()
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
		vigentes_habilitadas = [
			fila for fila in filas_instancia if fila.delegacion.activo
			and fila.estado in (ProgramacionPeriodo.ESTADO_ACTIVO, ProgramacionPeriodo.ESTADO_PROGRAMADO)
		]
		variantes = {}
		for programacion in (vigentes_habilitadas or filas_instancia):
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

		vigente_o_futura = any(estado in (
			ProgramacionPeriodo.ESTADO_ACTIVO, ProgramacionPeriodo.ESTADO_PROGRAMADO,
		) for estado, _, _ in variantes)
		inconsistente = len(variantes) > 1 or (
			vigente_o_futura and len(vigentes_habilitadas) != total_delegaciones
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
				'cantidad_delegaciones': sum(fila.delegacion.activo for fila in filas) if vigente_o_futura else len(filas),
				'total_delegaciones': total_delegaciones if vigente_o_futura else len(filas_instancia),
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
	item_formset = item_formset_factory(extra=0)(request.POST if any(
		clave.startswith('form-') for clave in request.POST
	) else None)
	if request.method == 'POST' and form.is_valid() and (not item_formset.is_bound or item_formset.is_valid()):
		inicio = form.cleaned_data['fecha_inicio']
		fin = form.cleaned_data['fecha_fin']
		creadas = 0
		hay_conflicto = False

		try:
			with transaction.atomic():
				delegaciones = [d for d in Delegacion.objects.select_for_update().order_by('pk') if d.activo]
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
					items = [
						fila.cleaned_data for fila in item_formset
						if fila.cleaned_data and not fila.cleaned_data.get('DELETE')
					]
					borrador = validar_items_para_guardar(
						form, items, request.POST.get('guardar_borrador') == '1', permite_borrador=True,
					)
				if not form.errors and not getattr(form, 'error_borrador', None):
					periodo = Periodo.objects.create(
						nombre=form.cleaned_data['nuevo_periodo_nombre'],
						estado=Periodo.ESTADO_INACTIVO,
						fecha_inicio=inicio,
						fecha_fin=fin,
						umbral_minimo_cumplimiento=form.cleaned_data['umbral_minimo_cumplimiento'],
						maximo_computable=form.cleaned_data['maximo_computable'],
						semaforo_verde=form.cleaned_data['semaforo_verde'],
						semaforo_ambar=form.cleaned_data['semaforo_ambar'],
						limite_felicitaciones=form.cleaned_data['limite_felicitaciones'],
						limite_penalizaciones=form.cleaned_data['limite_penalizaciones'],
					)
					for datos in items:
						item = ItemMeta.objects.create(periodo=periodo, **{
							campo: datos[campo] for campo in ('nombre', 'descripcion', 'meta', 'ponderacion', 'estado', 'delegacion')
						})
						item.roles.set(datos['roles'])
					registrar_evento(
						'Período creado desde programación', request=request,
						identificador_objetivo=str(periodo.pk), valor_nuevo=periodo.nombre,
					)
					periodo.delegaciones.set(delegaciones)
					instancia = InstanciaProgramacion.objects.create(
						periodo=periodo, numero=1, creado_por=request.user,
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
					iniciado = not borrador and iniciar_instancia_si_corresponde(instancia, inicio, request.user)
		except ValidationError as error:
			form.add_error(None, error)

		if not form.errors and not getattr(form, 'error_borrador', None):
			registrar_evento(
				'Programación general de período',
				request=request,
				identificador_objetivo=str(periodo.pk),
				valor_nuevo=(
					f'{periodo.nombre} · instancia {instancia.numero} · {inicio}–{fin} · '
					f'{creadas} programaciones técnicas creadas'
				),
			)
			if borrador:
				mensaje = f'«{periodo.nombre}» se guardó como borrador.'
			elif iniciado:
				mensaje = f'«{periodo.nombre}» se inició para todas las delegaciones.'
			else:
				mensaje = f'«{periodo.nombre}» se programó para todas las delegaciones.'
			messages.success(request, mensaje)
			return redirect('programacion_global')

	programaciones_timeline, inconsistencias_programacion = _lista_programaciones_globales()
	delegaciones_activas = Delegacion.objects.filter(activo=True).order_by('nombre')
	return render(request, 'gestorPeriodosApp/programacion_global.html', {
		'form': form,
		'puede_editar': puede_editar,
		'item_formset': item_formset,
		'delegaciones_activas': delegaciones_activas,
		'total_delegaciones': delegaciones_activas.count(),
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
	filas = list(instancia.programaciones.select_for_update().filter(delegacion__activo=True).order_by('pk'))
	estados_editables = (ProgramacionPeriodo.ESTADO_PROGRAMADO, ProgramacionPeriodo.ESTADO_ACTIVO)
	if (not filas or any(fila.estado not in estados_editables for fila in filas)
			or len({(fila.estado, fila.fecha_inicio, fila.fecha_fin) for fila in filas}) != 1
			or InstanciaProgramacion.objects.filter(periodo=instancia.periodo).exclude(pk=instancia.pk).exists()):
		messages.error(request, 'Esta programación histórica o inconsistente no admite cambios globales.')
		return redirect('programacion_global')
	return editar_periodo(request, instancia.periodo_id, instancia_programada=instancia)
