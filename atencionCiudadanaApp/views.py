from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from auditoriaApp.services import registrar_evento
from catalogosApp.models import SubAtencion
from loginApp.security import aplicar_filtro_delegacion, delegacion_filtro
from rolCRUDApp.decorators import role_permission_required
from sgr_project.exportar import exportar_excel
from sgr_project.modal import (
    eliminado_ok, es_peticion_ajax, guardado_ok, redirigir_a_modal, respuesta_formulario,
)
from sgr_project.paginacion import paginar
from .forms import AtencionCiudadanaForm
from .models import AtencionCiudadana


def _atenciones_visibles(request):
    queryset = AtencionCiudadana.objects.select_related(
        'tipo', 'subatencion', 'delegacion', 'usuario_responsable',
    ).all()
    return aplicar_filtro_delegacion(request, queryset, 'delegacion')


def _atenciones_filtradas(request, consulta):
    atenciones = _atenciones_visibles(request)
    if consulta:
        atenciones = atenciones.filter(
            Q(solicitante__icontains=consulta)
            | Q(tipo__nombre__icontains=consulta)
            | Q(subatencion__nombre__icontains=consulta)
            | Q(descripcion__icontains=consulta)
        )
    return atenciones


@role_permission_required('atenciones.view')
def lista_atenciones(request):
    consulta = request.GET.get('q', '').strip()
    page_obj, total = paginar(request, _atenciones_filtradas(request, consulta))
    return render(request, 'atencionCiudadanaApp/lista_atenciones.html', {
        'atenciones': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
    })


@role_permission_required('atenciones.view')
def exportar_atenciones(request):
    consulta = request.GET.get('q', '').strip()
    filas = []
    for a in _atenciones_filtradas(request, consulta):
        responsable = a.usuario_responsable.get_full_name() or a.usuario_responsable.username
        filas.append([
            a.solicitante, a.tipo.nombre, a.subatencion.nombre, a.delegacion.nombre,
            responsable, a.fecha_registro.strftime('%d/%m/%Y %H:%M'), a.descripcion,
        ])
    return exportar_excel(
        'atenciones.xlsx', 'Atenciones',
        ['Solicitante', 'Tipo', 'Sub atención', 'Delegación', 'Responsable', 'Fecha de registro', 'Descripción'],
        filas,
    )


@role_permission_required('atenciones.create')
def crear_atencion(request):
    redireccion = redirigir_a_modal(request, 'lista_atenciones', 'Nueva atención ciudadana')
    if redireccion:
        return redireccion
    delegacion_fija = delegacion_filtro(request)
    form = AtencionCiudadanaForm(request.POST or None, delegacion_fija=delegacion_fija)
    if request.method == 'POST' and form.is_valid():
        atencion = form.save(commit=False)
        atencion.usuario_responsable = request.user
        atencion.delegacion = delegacion_fija if delegacion_fija is not None else form.cleaned_data['delegacion']
        atencion.save()
        registrar_evento('Atención ciudadana registrada', request=request, identificador_objetivo=str(atencion.pk))
        messages.success(request, 'Atención ciudadana registrada correctamente.')
        return guardado_ok(request, reverse('lista_atenciones'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Guardar atención',
        })
    return render(request, 'atencionCiudadanaApp/atencion_form.html', {
        'form': form,
        'delegacion_fija': delegacion_fija,
        'subatenciones_activas': SubAtencion.objects.filter(estado=True).select_related('tipo_atencion'),
    })


@role_permission_required('atenciones.edit')
def editar_atencion(request, atencion_id):
    atencion = get_object_or_404(_atenciones_visibles(request), pk=atencion_id)
    redireccion = redirigir_a_modal(request, 'lista_atenciones', f'Editar atención #{atencion.pk}')
    if redireccion:
        return redireccion
    form = AtencionCiudadanaForm(
        request.POST or None,
        instance=atencion,
        delegacion_fija=atencion.delegacion,
    )
    if request.method == 'POST' and form.is_valid():
        atencion = form.save(commit=False)
        atencion.usuario_responsable = request.user
        atencion.save()
        registrar_evento(
            'Atención ciudadana actualizada', request=request,
            identificador_objetivo=str(atencion.pk),
        )
        messages.success(request, 'Atención ciudadana actualizada correctamente.')
        return guardado_ok(request, reverse('lista_atenciones'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Guardar cambios',
        })
    return render(request, 'atencionCiudadanaApp/atencion_form.html', {
        'form': form,
        'delegacion_fija': atencion.delegacion,
        'es_edicion': True,
    })


@role_permission_required('atenciones.delete')
@require_POST
def eliminar_atencion(request, atencion_id):
    atencion = get_object_or_404(_atenciones_visibles(request), pk=atencion_id)
    atencion.delete(user=request.user)
    registrar_evento('Atención ciudadana eliminada (recuperable)', request=request, identificador_objetivo=str(atencion_id))
    messages.warning(request, 'Atención ciudadana movida a la papelera y recuperable.')
    return eliminado_ok(request, reverse('lista_atenciones'), 'Atención ciudadana movida a la papelera.')
