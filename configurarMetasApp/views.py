from decimal import Decimal

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Prefetch, Q
from django.forms import formset_factory
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from auditoriaApp.services import registrar_evento
from ficha_desempeno.services import sincronizar_items_del_periodo
from gestion_institucional.models import Delegacion
from gestorPeriodosApp.models import ProgramacionPeriodo
from rolCRUDApp.decorators import capability_required, role_permission_required
from sgr_project.codigos import generar_codigo
from sgr_project.exportar import exportar_excel
from sgr_project.modal import eliminado_ok, es_peticion_ajax, guardado_ok, respuesta_formulario
from sgr_project.paginacion import paginar
from .forms import ItemForm, PeriodoForm
from .models import ItemMeta, Periodo

def item_formset_factory(extra=1):
    return formset_factory(ItemForm, extra=extra, can_delete=True)

PLANTILLA_MODAL = 'configurarMetasApp/_periodo_form.html'


def _contexto_modal(request, periodo_form, item_formset, periodo=None):
    return {
        'periodo_form': periodo_form,
        'item_formset': item_formset,
        'periodo': periodo,
        'form_action': request.path,
        'items_inhabilitados': periodo.items.filter(delegacion__activo=False, estado=True).select_related('delegacion').prefetch_related('roles') if periodo else (),
    }


def _error_ponderaciones_por_rol(items, rechazar_duplicados=False):
    totales = {}
    nombres = {}
    identidades = set()
    from gestorPeriodosApp.services import normalizar_nombre_item

    for item in items:
        if not item.get('estado', True):
            continue
        for rol_asignado in item['roles']:
            delegacion = item.get('delegacion')
            rol_id = (delegacion.pk if delegacion else None, rol_asignado.pk)
            clave = (rol_id, normalizar_nombre_item(item['nombre']))
            if clave in identidades:
                mensaje = f'El rol «{rol_asignado.nombre}» tiene ítems repetidos: «{item["nombre"]}».'
                if rechazar_duplicados:
                    raise ValidationError(mensaje)
                return mensaje
            identidades.add(clave)
            totales[rol_id] = totales.get(rol_id, Decimal('0')) + item['ponderacion']
            nombres[rol_id] = f"{delegacion.nombre if delegacion else 'Común'} · {rol_asignado.nombre}"

    desajustes = [
        f'{nombres[rol_id]}: {total}%'
        for rol_id, total in totales.items()
        if total != Decimal('100')
    ]
    if desajustes:
        return (
            'La ponderación de los ítems de cada rol debe sumar exactamente 100%: '
            + ', '.join(desajustes) + '.'
        )
    return None


def validar_items_para_guardar(formulario, items, confirmar_borrador=False, permite_borrador=False):
    """Valida la medición sin confundir un borrador con un formulario inválido."""
    activos = [item for item in items if item['estado']]
    for item in activos:
        if any(not rol.estado for rol in item['roles']):
            formulario.add_error(None, 'Los ítems activos solo pueden asociarse a roles activos.')
            return False
    try:
        error = _error_ponderaciones_por_rol(activos, rechazar_duplicados=True)
        if not activos:
            error = 'Agrega al menos un ítem activo al período.'
    except ValidationError as error:
        formulario.add_error(None, error)
        return False
    if error and (not permite_borrador or not confirmar_borrador):
        if permite_borrador:
            formulario.error_borrador = error
        else:
            formulario.add_error(None, error)
    return bool(error)


def _items_editables(periodo):
    items = periodo.items.filter(estado=True).exclude(delegacion__activo=False).prefetch_related('roles')
    return [
        {'id': item.pk, 'roles': list(item.roles.all()), 'delegacion': item.delegacion_id,
         'nombre': item.nombre, 'descripcion': item.descripcion, 'meta': item.meta,
         'ponderacion': item.ponderacion, 'estado': item.estado}
        for item in items
    ]


def _guardar_periodo(request, periodo=None, instancia_programada=None):
    inicial = ({campo: getattr(periodo, campo) for campo in
                ('nombre', 'maximo_computable')} if periodo else {})
    periodo_form = PeriodoForm(request.POST, periodo=periodo, instancia=instancia_programada, initial=inicial,
                               auto_id='edit_%s' if es_peticion_ajax(request) else 'id_%s')
    item_formset = item_formset_factory(extra=1 if periodo is None else 0)(
        request.POST, auto_id='edit_%s' if es_peticion_ajax(request) else 'id_%s',
    )

    if periodo_form.is_valid() and item_formset.is_valid():
        items = [
            {
                'id': form.cleaned_data.get('id'),
                'roles': form.cleaned_data['roles'],
                'delegacion': form.cleaned_data['delegacion'],
                'nombre': form.cleaned_data['nombre'],
                'descripcion': form.cleaned_data.get('descripcion', ''),
                'meta': form.cleaned_data['meta'],
                'ponderacion': form.cleaned_data['ponderacion'],
                'estado': form.cleaned_data.get('estado', True),
            }
            for form in item_formset
            if form.cleaned_data and not form.cleaned_data.get('DELETE', False)
        ]
        permite_borrador = instancia_programada is not None and periodo.estado != Periodo.ESTADO_ACTIVO
        borrador = validar_items_para_guardar(
            periodo_form, items, request.POST.get('guardar_borrador') == '1', permite_borrador,
        )
        if not periodo_form.errors and not getattr(periodo_form, 'error_borrador', None):
            valores = {
                'nombre': periodo_form.cleaned_data['nombre'],
                'umbral_minimo_cumplimiento': periodo_form.cleaned_data.get('umbral_minimo_cumplimiento'),
                'maximo_computable': periodo_form.cleaned_data.get('maximo_computable'),
                'semaforo_verde': periodo_form.cleaned_data.get('semaforo_verde'),
                'semaforo_ambar': periodo_form.cleaned_data.get('semaforo_ambar'),
                'limite_felicitaciones': periodo_form.cleaned_data['limite_felicitaciones'],
                'limite_penalizaciones': periodo_form.cleaned_data['limite_penalizaciones'],
            }
            items_modificados = False
            try:
                with transaction.atomic():
                    if periodo is None:
                        periodo = Periodo.objects.create(
                            **valores,
                            estado=Periodo.ESTADO_INACTIVO,
                        )
                        mensaje = 'Período creado correctamente.'
                        delegaciones_anteriores = set()
                    else:
                        delegaciones_anteriores = set(
                            periodo.delegaciones.values_list('pk', flat=True)
                        )
                        for campo, valor in valores.items():
                            setattr(periodo, campo, valor)
                        if instancia_programada is not None:
                            valores.update(fecha_inicio=periodo_form.cleaned_data['fecha_inicio'],
                                           fecha_fin=periodo_form.cleaned_data['fecha_fin'])
                            for campo in ('fecha_inicio', 'fecha_fin'):
                                setattr(periodo, campo, valores[campo])
                            instancia_programada.programaciones.filter(
                                estado__in=(ProgramacionPeriodo.ESTADO_ACTIVO, ProgramacionPeriodo.ESTADO_PROGRAMADO),
                            ).update(
                                fecha_inicio=periodo.fecha_inicio, fecha_fin=periodo.fecha_fin,
                            )
                        periodo.save(update_fields=list(valores))
                        mensaje = 'Período actualizado correctamente.'
                    delegaciones_nuevas = set(
                        Delegacion.objects.filter(activo=True).values_list('pk', flat=True)
                    )
                    periodo.delegaciones.set(delegaciones_nuevas)

                    # Upsert de ítems: se actualizan los existentes y solo se crean/eliminan
                    # los que realmente cambian. Así no se destruye la identidad de los ítems
                    # (referenciados por Compromiso.area_apoyo y por el M2M rol.items) ni se
                    # ensucia la auditoría con borrados/recreaciones masivas en cada guardado.
                    existentes = {
                        item.pk: item for item in periodo.items.prefetch_related('roles').all()
                    }
                    conservados = set()
                    for datos in items:
                        original = existentes.get(datos.get('id'))
                        if original and original.delegacion_id and not original.delegacion.activo:
                            raise ValidationError('Los ítems de delegaciones inhabilitadas son de solo lectura.')
                        item_id = datos.pop('id', None)
                        roles = datos.pop('roles')
                        item = existentes.get(item_id) if item_id else None
                        if item is None:
                            item = ItemMeta.objects.create(
                                periodo=periodo, codigo=generar_codigo('ITM'), **datos,
                            )
                            item.roles.set(roles)
                            items_modificados = True
                            continue
                        cambios = {
                            campo: valor for campo, valor in datos.items()
                            if getattr(item, campo) != valor
                        }
                        if cambios:
                            for campo, valor in cambios.items():
                                setattr(item, campo, valor)
                            item.save(update_fields=list(cambios))
                            items_modificados = True
                        roles_actuales = set(item.roles.values_list('pk', flat=True))
                        roles_nuevos = {rol_asignado.pk for rol_asignado in roles}
                        if roles_actuales != roles_nuevos:
                            item.roles.set(roles)
                            items_modificados = True
                        conservados.add(item.pk)
                    for pk, item in existentes.items():
                        if pk not in conservados:
                            if item.estado and (not item.delegacion_id or item.delegacion.activo):
                                item.estado = False
                                item.save(update_fields=['estado'])
                                items_modificados = True

                    if permite_borrador:
                        from gestorPeriodosApp.services import iniciar_instancia_si_corresponde

                        if borrador:
                            mensaje = 'Borrador actualizado.'
                        elif iniciar_instancia_si_corresponde(instancia_programada, periodo.fecha_inicio, request.user):
                            mensaje = 'Período iniciado para todas las delegaciones.'

                    if periodo.programaciones.exists() or periodo.items.filter(
                        items_desempeno__isnull=False,
                    ).exists():
                        sincronizar_items_del_periodo(periodo, delegaciones_anteriores)
            except ValidationError as error:
                periodo_form.add_error(None, error)
            else:
                messages.success(request, mensaje)
                # Solo se registra si los ítems realmente cambiaron (crear/editar/eliminar);
                # renombrar el período no debe declarar "ítems definidos".
                if items_modificados:
                    registrar_evento('Ítems de metas definidos', request=request, identificador_objetivo=str(periodo.pk))
                return guardado_ok(request, reverse('programacion_global' if instancia_programada else 'periodos_lista'))

    if es_peticion_ajax(request):
        return respuesta_formulario(request, PLANTILLA_MODAL, _contexto_modal(request, periodo_form, item_formset, periodo))
    return render(request, 'configurarMetasApp/periodo_form.html', {
        'periodo_form': periodo_form,
        'item_formset': item_formset,
        'periodo': periodo,
        'items_inhabilitados': periodo.items.filter(delegacion__activo=False, estado=True).select_related('delegacion').prefetch_related('roles') if periodo else (),
    })


@role_permission_required('metas.view')
def periodos_lista(request):
    consulta = request.GET.get('q', '').strip()
    periodos = Periodo.objects.prefetch_related(
        'items__roles',
        Prefetch(
            'delegaciones',
            queryset=Delegacion.objects.filter(activo=True).order_by('nombre'),
            to_attr='delegaciones_activas',
        ),
    ).all()
    if consulta:
        periodos = periodos.filter(
            Q(nombre__icontains=consulta) | Q(items__nombre__icontains=consulta)
        ).distinct()
    page_obj, total = paginar(request, periodos)
    return render(request, 'configurarMetasApp/periodos_lista.html', {
        'periodos': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
    })


@role_permission_required('metas.view')
def exportar_periodos(request):
    consulta = request.GET.get('q', '').strip()
    periodos = Periodo.objects.prefetch_related(
        'items__roles',
        Prefetch(
            'delegaciones',
            queryset=Delegacion.objects.filter(activo=True).order_by('nombre'),
            to_attr='delegaciones_activas',
        ),
    ).all()
    if consulta:
        periodos = periodos.filter(
            Q(nombre__icontains=consulta) | Q(items__nombre__icontains=consulta)
        ).distinct()
    filas = []
    for periodo in periodos:
        for item in periodo.items.all():
            filas.append([
                item.codigo, periodo.nombre,
                ', '.join(delegacion.nombre for delegacion in periodo.delegaciones_activas),
                item.nombre, item.descripcion,
                ', '.join(rol_asignado.nombre for rol_asignado in item.roles.all()),
                str(item.meta), str(item.ponderacion), 'Activo' if item.estado else 'Inactivo',
            ])
    return exportar_excel(
        'items-metas.xlsx', 'Ítems y metas',
        [
            'Código', 'Período', 'Delegaciones activas (también incluye inactivas)',
            'Ítem', 'Descripción', 'Roles', 'Meta', 'Ponderación', 'Estado',
        ],
        filas,
    )


@capability_required('abrir_periodos')
@role_permission_required('metas.create')
def crear_periodo(request):
    if request.method == 'POST':
        return _guardar_periodo(request)
    if es_peticion_ajax(request):
        return respuesta_formulario(
            request, PLANTILLA_MODAL,
            _contexto_modal(request, PeriodoForm(), item_formset_factory()()),
        )
    return render(request, 'configurarMetasApp/periodo_form.html', {
        'periodo_form': PeriodoForm(),
        'item_formset': item_formset_factory()(),
    })


@capability_required('abrir_periodos')
@role_permission_required('metas.edit')
def editar_periodo(request, periodo_id, instancia_programada=None):
    periodo = get_object_or_404(Periodo, pk=periodo_id)
    if periodo.estado == Periodo.ESTADO_CERRADO and not periodo.permite_edicion:
        messages.error(request, 'El período está cerrado. Habilita la edición o reábrelo para modificarlo.')
        return redirect('periodos_lista')
    if instancia_programada is None and periodo.estado == Periodo.ESTADO_INACTIVO:

        programada = periodo.programaciones.filter(
            estado=ProgramacionPeriodo.ESTADO_PROGRAMADO,
        ).order_by('pk').first()
        if programada:
            return guardado_ok(request, reverse('editar_programacion', args=[programada.instancia_id]))
    if request.method == 'POST':
        return _guardar_periodo(request, periodo, instancia_programada)
    item_formset = item_formset_factory(extra=0)(
        initial=_items_editables(periodo), auto_id='edit_%s' if es_peticion_ajax(request) else 'id_%s',
    )
    inicial = {
        'nombre': periodo.nombre,
        'umbral_minimo_cumplimiento': periodo.umbral_minimo_cumplimiento,
        'maximo_computable': periodo.maximo_computable,
        'semaforo_verde': periodo.semaforo_verde,
        'semaforo_ambar': periodo.semaforo_ambar,
        'limite_felicitaciones': periodo.limite_felicitaciones,
        'limite_penalizaciones': periodo.limite_penalizaciones,
    }
    if es_peticion_ajax(request):
        return respuesta_formulario(request, PLANTILLA_MODAL, _contexto_modal(
            request, PeriodoForm(initial=inicial, periodo=periodo, instancia=instancia_programada, auto_id='edit_%s'), item_formset, periodo,
        ))
    return render(request, 'configurarMetasApp/periodo_form.html', {
        'periodo_form': PeriodoForm(initial=inicial, periodo=periodo, instancia=instancia_programada),
        'item_formset': item_formset,
        'periodo': periodo,
        'items_inhabilitados': periodo.items.filter(delegacion__activo=False, estado=True).select_related('delegacion').prefetch_related('roles') if periodo else (),
    })


@capability_required('abrir_periodos')
@role_permission_required('metas.create')
def agregar_item(request, periodo_id):
    periodo = get_object_or_404(Periodo, pk=periodo_id)
    if periodo.estado == Periodo.ESTADO_CERRADO and not periodo.permite_edicion:
        messages.error(request, 'El período está cerrado. No se pueden agregar ítems.')
        return redirect('periodos_lista')
    form = ItemForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        items = [
            {
                'nombre': item.nombre, 'ponderacion': item.ponderacion,
                'roles': item.roles.all(), 'delegacion': item.delegacion,
            }
            for item in periodo.items.filter(estado=True).prefetch_related('roles').all()
        ]
        items.append({
            'nombre': form.cleaned_data['nombre'],
            'ponderacion': form.cleaned_data['ponderacion'],
            'delegacion': form.cleaned_data['delegacion'],
            'roles': form.cleaned_data['roles'],
        })
        error_ponderaciones = _error_ponderaciones_por_rol(items)
        if error_ponderaciones:
            form.add_error(None, error_ponderaciones)
        else:
            item = ItemMeta.objects.create(
                periodo=periodo,
                delegacion=form.cleaned_data['delegacion'],
                codigo=generar_codigo('ITM'),
                nombre=form.cleaned_data['nombre'],
                descripcion=form.cleaned_data.get('descripcion', ''),
                meta=form.cleaned_data['meta'],
                ponderacion=form.cleaned_data['ponderacion'],
                estado=form.cleaned_data.get('estado', True),
            )
            item.roles.set(form.cleaned_data['roles'])
            registrar_evento('Ítem de meta agregado', request=request, identificador_objetivo=str(periodo.pk))
            messages.success(request, f'Ítem agregado al período "{periodo.nombre}".')
            return guardado_ok(request, reverse('periodos_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Agregar ítem',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Agregar ítem a {periodo.nombre}',
        'description': 'Agrega un nuevo ítem al período. Ajusta luego las ponderaciones desde "Editar período".',
        'button_label': 'Agregar ítem',
        'secondary_url': 'periodos_lista',
        'secondary_label': 'Volver a períodos',
    })


@capability_required('abrir_periodos')
@role_permission_required('metas.delete')
@require_POST
def eliminar_periodo(request, periodo_id):
    if request.method == 'POST':
        Periodo.objects.filter(pk=periodo_id).delete()
        messages.warning(request, 'El período fue eliminado.')
    return eliminado_ok(request, reverse('periodos_lista'), 'El período fue eliminado.')


@role_permission_required('metas.view')
def comparar_periodos(request):
    """Compara los parámetros (metas, ponderaciones, umbrales) de dos o más períodos (RF-038)."""
    ids = [i for i in request.GET.getlist('periodo') if i.isdigit()]
    prefetched = [
        'items__roles',
        Prefetch(
            'delegaciones',
            queryset=Delegacion.objects.filter(activo=True).order_by('nombre'),
            to_attr='delegaciones_activas',
        ),
    ]
    periodos = Periodo.objects.prefetch_related(*prefetched).order_by('-creado_en')
    if ids:
        seleccionados = list(
            Periodo.objects.filter(pk__in=ids).prefetch_related(*prefetched)
        )
    else:
        seleccionados = list(periodos[:2])
    return render(request, 'configurarMetasApp/comparar_periodos.html', {
        'periodos': periodos,
        'seleccionados': seleccionados,
        'ids_seleccionados': [str(p.pk) for p in seleccionados],
    })
