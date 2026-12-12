from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from atencionCiudadanaApp.models import AtencionCiudadana
from atencion_social.models import AtencionCaso
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from auditoriaApp.services import registrar_evento
from loginApp.security import es_vision_global
from rolCRUDApp.decorators import role_permission_required
from sgr_project.exportar import exportar_excel
from sgr_project.modal import eliminado_ok, es_peticion_ajax, guardado_ok, respuesta_formulario
from sgr_project.paginacion import paginar
from .forms import (
    ActividadServicioForm,
    AreaApoyoForm,
    CargoForm,
    SubAtencionForm,
    TipoAtencionForm,
    UnidadForm,
)
from .models import ActividadServicio, AreaApoyo, Cargo, SubAtencion, TipoAtencion, Unidad


# ---------------------------------------------------------------- Tipos de atención
def _tipos_filtrados(consulta):
    tipos = TipoAtencion.objects.prefetch_related('subatenciones').filter(retirado=False)
    if consulta:
        tipos = tipos.filter(
            Q(nombre__icontains=consulta)
            | Q(codigo__icontains=consulta)
            | Q(descripcion__icontains=consulta)
            | Q(subatenciones__nombre__icontains=consulta)
        ).distinct()
    return tipos


@role_permission_required('catalogos.view')
def tipos_lista(request):
    consulta = request.GET.get('q', '').strip()
    page_obj, total = paginar(request, _tipos_filtrados(consulta))
    return render(request, 'catalogosApp/tipos_lista.html', {
        'tipos': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
    })


@role_permission_required('catalogos.view')
def exportar_tipos(request):
    consulta = request.GET.get('q', '').strip()
    filas = [
        [t.codigo, t.nombre, t.descripcion, 'Activo' if t.estado else 'Inactivo',
         ', '.join(s.nombre for s in t.subatenciones.all())]
        for t in _tipos_filtrados(consulta)
    ]
    return exportar_excel(
        'tipos-atencion.xlsx', 'Tipos de atención',
        ['Código', 'Nombre', 'Descripción', 'Estado', 'Sub atenciones'],
        filas,
    )


@role_permission_required('catalogos.create')
def crear_tipo(request):
    form = TipoAtencionForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        tipo = form.save()
        registrar_evento('Tipo de atención creado', request=request, identificador_objetivo=tipo.nombre)
        messages.success(request, 'Tipo de atención creado correctamente.')
        return guardado_ok(request, reverse('tipos_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar tipo',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': 'Nuevo tipo de atención',
        'description': 'Registra un tipo de atención del catálogo.',
        'button_label': 'Guardar tipo',
        'secondary_url': 'tipos_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('catalogos.edit')
def editar_tipo(request, tipo_id):
    tipo = get_object_or_404(TipoAtencion, pk=tipo_id, retirado=False)
    form = TipoAtencionForm(request.POST or None, instance=tipo)
    if request.method == 'POST' and form.is_valid():
        form.save()
        registrar_evento('Tipo de atención editado', request=request, identificador_objetivo=tipo.nombre)
        messages.success(request, 'Tipo de atención actualizado correctamente.')
        return guardado_ok(request, reverse('tipos_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar cambios',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Editar tipo de atención: {tipo.nombre}',
        'description': 'Actualiza los datos del tipo de atención.',
        'button_label': 'Guardar cambios',
        'secondary_url': 'tipos_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('catalogos.delete')
@require_POST
@transaction.atomic
def eliminar_tipo(request, tipo_id):
    tipo = get_object_or_404(TipoAtencion.objects.select_for_update(), pk=tipo_id, retirado=False)
    subtipos = list(tipo.subatenciones.select_for_update().values_list('pk', flat=True))
    usado = AtencionCiudadana.all_objects.filter(
        Q(tipo=tipo) | Q(subatencion_id__in=subtipos)
    ).exists() or AtencionCaso.all_objects.filter(
        Q(tipo_atencion=tipo) | Q(subtipo_atencion_id__in=subtipos)
    ).exists()
    if usado:
        tipo.retirado = True
        tipo.estado = False
        tipo.save(update_fields=['retirado', 'estado'])
        tipo.subatenciones.update(estado=False)
        resultado = 'retirado del catálogo'
    else:
        tipo.delete()
        resultado = 'eliminado correctamente'
    mensaje = f'Tipo de atención "{tipo.nombre}" {resultado}.'
    registrar_evento(f'Tipo de atención {resultado}', request=request, identificador_objetivo=tipo.nombre)
    messages.success(request, mensaje)
    return eliminado_ok(request, reverse('tipos_lista'), mensaje)


# ---------------------------------------------------------------- Sub atenciones (se gestionan dentro de Tipos de atención)
@role_permission_required('catalogos.create')
def crear_subatencion(request, tipo_id=None):
    form = SubAtencionForm(request.POST or None)
    if tipo_id is not None:
        form.fields['tipo_atencion'].initial = tipo_id
    if request.method == 'POST' and form.is_valid():
        subatencion = form.save()
        registrar_evento('Sub atención creada', request=request, identificador_objetivo=str(subatencion))
        messages.success(request, 'Sub atención creada correctamente.')
        return guardado_ok(request, reverse('tipos_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar sub atención',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': 'Nueva sub atención',
        'description': 'Registra una sub atención asociada a un tipo de atención.',
        'button_label': 'Guardar sub atención',
        'secondary_url': 'tipos_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('catalogos.edit')
def editar_subatencion(request, subatencion_id):
    subatencion = get_object_or_404(SubAtencion, pk=subatencion_id, tipo_atencion__retirado=False)
    form = SubAtencionForm(request.POST or None, instance=subatencion)
    if request.method == 'POST' and form.is_valid():
        form.save()
        registrar_evento('Sub atención editada', request=request, identificador_objetivo=str(subatencion))
        messages.success(request, 'Sub atención actualizada correctamente.')
        return guardado_ok(request, reverse('tipos_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar cambios',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Editar sub atención: {subatencion.nombre}',
        'description': 'Actualiza los datos de la sub atención.',
        'button_label': 'Guardar cambios',
        'secondary_url': 'tipos_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('catalogos.delete')
@require_POST
def eliminar_subatencion(request, subatencion_id):
    subatencion = get_object_or_404(SubAtencion, pk=subatencion_id, tipo_atencion__retirado=False)
    nombre = subatencion.nombre
    subatencion.delete()
    registrar_evento('Sub atención eliminada', request=request, identificador_objetivo=nombre)
    messages.success(request, f'Sub atención "{nombre}" eliminada correctamente.')
    return eliminado_ok(request, reverse('tipos_lista'), f'Sub atención "{nombre}" eliminada correctamente.')


# ---------------------------------------------------------------- Actividades y servicios (RF-004)
def _actividades_servicios_filtrados(consulta):
    actividades = ActividadServicio.objects.all()
    if consulta:
        actividades = actividades.filter(
            Q(nombre__icontains=consulta)
            | Q(codigo__icontains=consulta)
            | Q(descripcion__icontains=consulta)
        )
    return actividades


@role_permission_required('catalogos.view')
def actividades_servicios_lista(request):
    consulta = request.GET.get('q', '').strip()
    page_obj, total = paginar(request, _actividades_servicios_filtrados(consulta))
    return render(request, 'catalogosApp/actividades_servicios_lista.html', {
        'actividades': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
    })


@role_permission_required('catalogos.view')
def exportar_actividades_servicios(request):
    consulta = request.GET.get('q', '').strip()
    filas = [
        [a.codigo, a.nombre, a.descripcion, 'Activo' if a.estado else 'Inactivo']
        for a in _actividades_servicios_filtrados(consulta)
    ]
    return exportar_excel(
        'actividades-servicios.xlsx', 'Actividades y servicios',
        ['Código', 'Nombre', 'Descripción', 'Estado'], filas,
    )


@role_permission_required('catalogos.create')
def crear_actividad_servicio(request):
    form = ActividadServicioForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        actividad = form.save()
        registrar_evento('Actividad o servicio creado', request=request, identificador_objetivo=actividad.nombre)
        messages.success(request, 'Actividad o servicio creado correctamente.')
        return guardado_ok(request, reverse('actividades_servicios_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': 'Nueva actividad o servicio',
        'description': 'Registra una actividad o servicio del catálogo municipal.',
        'button_label': 'Guardar',
        'secondary_url': 'actividades_servicios_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('catalogos.edit')
def editar_actividad_servicio(request, actividad_id):
    actividad = get_object_or_404(ActividadServicio, pk=actividad_id)
    form = ActividadServicioForm(request.POST or None, instance=actividad)
    if request.method == 'POST' and form.is_valid():
        form.save()
        registrar_evento('Actividad o servicio editado', request=request, identificador_objetivo=actividad.nombre)
        messages.success(request, 'Actividad o servicio actualizado correctamente.')
        return guardado_ok(request, reverse('actividades_servicios_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar cambios',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Editar actividad o servicio: {actividad.nombre}',
        'description': 'Actualiza los datos de la actividad o servicio.',
        'button_label': 'Guardar cambios',
        'secondary_url': 'actividades_servicios_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('catalogos.delete')
@require_POST
def eliminar_actividad_servicio(request, actividad_id):
    actividad = get_object_or_404(ActividadServicio, pk=actividad_id)
    nombre = actividad.nombre
    actividad.delete()
    registrar_evento('Actividad o servicio eliminado', request=request, identificador_objetivo=nombre)
    messages.success(request, f'Actividad o servicio "{nombre}" eliminado correctamente.')
    return eliminado_ok(request, reverse('actividades_servicios_lista'), f'Actividad o servicio "{nombre}" eliminado correctamente.')


# ---------------------------------------------------------------- Unidades / catálogos (RF-004)
def _unidades_filtradas(consulta):
    unidades = Unidad.objects.all()
    if consulta:
        unidades = unidades.filter(
            Q(nombre__icontains=consulta)
            | Q(codigo__icontains=consulta)
            | Q(descripcion__icontains=consulta)
        )
    return unidades


@role_permission_required('catalogos.view')
def unidades_lista(request):
    consulta = request.GET.get('q', '').strip()
    page_obj, total = paginar(request, _unidades_filtradas(consulta))
    return render(request, 'catalogosApp/unidades_lista.html', {
        'unidades': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
    })


@role_permission_required('catalogos.create')
def crear_unidad(request):
    form = UnidadForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        unidad = form.save()
        registrar_evento('Unidad creada', request=request, identificador_objetivo=unidad.nombre)
        messages.success(request, 'Unidad creada correctamente.')
        return guardado_ok(request, reverse('unidades_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar unidad',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': 'Nueva unidad / catálogo',
        'description': 'Registra una unidad o catálogo municipal que agrupa tipos de atención.',
        'button_label': 'Guardar unidad',
        'secondary_url': 'unidades_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('catalogos.edit')
def editar_unidad(request, unidad_id):
    unidad = get_object_or_404(Unidad, pk=unidad_id)
    form = UnidadForm(request.POST or None, instance=unidad)
    if request.method == 'POST' and form.is_valid():
        form.save()
        registrar_evento('Unidad editada', request=request, identificador_objetivo=unidad.nombre)
        messages.success(request, 'Unidad actualizada correctamente.')
        return guardado_ok(request, reverse('unidades_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar cambios',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Editar unidad: {unidad.nombre}',
        'description': 'Actualiza los datos de la unidad.',
        'button_label': 'Guardar cambios',
        'secondary_url': 'unidades_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('catalogos.delete')
@require_POST
def eliminar_unidad(request, unidad_id):
    unidad = get_object_or_404(Unidad, pk=unidad_id)
    nombre = unidad.nombre
    unidad.delete()
    registrar_evento('Unidad eliminada', request=request, identificador_objetivo=nombre)
    messages.success(request, f'Unidad "{nombre}" eliminada correctamente.')
    return eliminado_ok(request, reverse('unidades_lista'), f'Unidad "{nombre}" eliminada correctamente.')


# ---------------------------------------------------------------- Áreas de apoyo (RF-004/RF-016)
def _areas_apoyo_filtradas(consulta):
    areas = AreaApoyo.objects.prefetch_related('usuarios').all()
    if consulta:
        areas = areas.filter(
            Q(nombre__icontains=consulta)
            | Q(codigo__icontains=consulta)
            | Q(descripcion__icontains=consulta)
        )
    return areas


def _exigir_admin_areas_apoyo(request):
    if not es_vision_global(request.user):
        raise PermissionDenied('Solo administradores pueden modificar las áreas de apoyo.')


@role_permission_required('catalogos.view')
def areas_apoyo_lista(request):
    consulta = request.GET.get('q', '').strip()
    page_obj, total = paginar(request, _areas_apoyo_filtradas(consulta))
    return render(request, 'catalogosApp/areas_apoyo_lista.html', {
        'areas': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
        'puede_administrar_areas': es_vision_global(request.user),
    })


@role_permission_required('catalogos.create')
def crear_area_apoyo(request):
    _exigir_admin_areas_apoyo(request)
    form = AreaApoyoForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        area = form.save()
        registrar_evento('Área de apoyo creada', request=request, identificador_objetivo=area.nombre)
        messages.success(request, 'Área de apoyo creada correctamente.')
        return guardado_ok(request, reverse('areas_apoyo_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar área',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': 'Nueva área de apoyo',
        'description': 'Registra un área de apoyo y los usuarios que la integran.',
        'button_label': 'Guardar área',
        'secondary_url': 'areas_apoyo_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('catalogos.edit')
def editar_area_apoyo(request, area_id):
    _exigir_admin_areas_apoyo(request)
    area = get_object_or_404(AreaApoyo, pk=area_id)
    form = AreaApoyoForm(request.POST or None, instance=area)
    if request.method == 'POST' and form.is_valid():
        form.save()
        registrar_evento('Área de apoyo editada', request=request, identificador_objetivo=area.nombre)
        messages.success(request, 'Área de apoyo actualizada correctamente.')
        return guardado_ok(request, reverse('areas_apoyo_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar cambios',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Editar área de apoyo: {area.nombre}',
        'description': 'Actualiza los datos del área de apoyo y sus usuarios.',
        'button_label': 'Guardar cambios',
        'secondary_url': 'areas_apoyo_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('catalogos.delete')
@require_POST
def eliminar_area_apoyo(request, area_id):
    _exigir_admin_areas_apoyo(request)
    area = get_object_or_404(AreaApoyo, pk=area_id)
    nombre = area.nombre
    area.delete()
    registrar_evento('Área de apoyo eliminada', request=request, identificador_objetivo=nombre)
    messages.success(request, f'Área de apoyo "{nombre}" eliminada correctamente.')
    return eliminado_ok(request, reverse('areas_apoyo_lista'), f'Área de apoyo "{nombre}" eliminada correctamente.')


# ---------------------------------------------------------------- Cargos (RF-004/RF-008)
def _cargos_filtrados(consulta):
    cargos = Cargo.objects.select_related('unidad').all()
    if consulta:
        cargos = cargos.filter(
            Q(nombre__icontains=consulta)
            | Q(codigo__icontains=consulta)
            | Q(descripcion__icontains=consulta)
            | Q(unidad__nombre__icontains=consulta)
        )
    return cargos


@role_permission_required('catalogos.view')
def cargos_lista(request):
    consulta = request.GET.get('q', '').strip()
    page_obj, total = paginar(request, _cargos_filtrados(consulta))
    return render(request, 'catalogosApp/cargos_lista.html', {
        'cargos': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
    })


@role_permission_required('catalogos.view')
def exportar_cargos(request):
    consulta = request.GET.get('q', '').strip()
    filas = [
        [c.codigo, c.nombre, c.unidad.nombre if c.unidad_id else '', c.descripcion,
         'Activo' if c.estado else 'Inactivo']
        for c in _cargos_filtrados(consulta)
    ]
    return exportar_excel(
        'cargos.xlsx', 'Cargos',
        ['Código', 'Nombre', 'Unidad', 'Descripción', 'Estado'], filas,
    )


@role_permission_required('catalogos.create')
def crear_cargo(request):
    form = CargoForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        cargo = form.save()
        registrar_evento('Cargo creado', request=request, identificador_objetivo=cargo.nombre)
        messages.success(request, 'Cargo creado correctamente.')
        return guardado_ok(request, reverse('cargos_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar cargo',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': 'Nuevo cargo',
        'description': 'Registra un cargo municipal para las fichas de desempeño.',
        'button_label': 'Guardar cargo',
        'secondary_url': 'cargos_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('catalogos.edit')
def editar_cargo(request, cargo_id):
    cargo = get_object_or_404(Cargo, pk=cargo_id)
    form = CargoForm(request.POST or None, instance=cargo)
    if request.method == 'POST' and form.is_valid():
        form.save()
        registrar_evento('Cargo editado', request=request, identificador_objetivo=cargo.nombre)
        messages.success(request, 'Cargo actualizado correctamente.')
        return guardado_ok(request, reverse('cargos_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar cambios',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Editar cargo: {cargo.nombre}',
        'description': 'Actualiza los datos del cargo.',
        'button_label': 'Guardar cambios',
        'secondary_url': 'cargos_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('catalogos.delete')
@require_POST
def eliminar_cargo(request, cargo_id):
    cargo = get_object_or_404(Cargo, pk=cargo_id)
    nombre = cargo.nombre
    if cargo.funcionarios.exists():
        messages.error(request, 'No se puede eliminar un cargo asociado a funcionarios.')
        return eliminado_ok(request, reverse('cargos_lista'), 'Cargo con funcionarios asociados.')
    cargo.delete()
    registrar_evento('Cargo eliminado', request=request, identificador_objetivo=nombre)
    messages.success(request, f'Cargo "{nombre}" eliminado correctamente.')
    return eliminado_ok(request, reverse('cargos_lista'), f'Cargo "{nombre}" eliminado correctamente.')
