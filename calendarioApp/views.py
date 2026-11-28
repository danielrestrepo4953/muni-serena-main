from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from agenda_colectiva.models import Compromiso
from auditoriaApp.services import registrar_evento
from rolCRUDApp.decorators import capability_required, role_permission_required
from sgr_project.modal import es_peticion_ajax, guardado_ok, redirigir_a_modal, respuesta_formulario
from sgr_project.paginacion import paginar
from .forms import TrimestreForm
from .models import Trimestre, bloquear_calendario


@role_permission_required('calendario.view')
def calendario(request):
    consulta = request.GET.get('q', '').strip()
    trimestres = Trimestre.objects.prefetch_related(
        'compromisos__territorio', 'compromisos__responsable',
    ).all()
    if consulta:
        trimestres = trimestres.filter(nombre__icontains=consulta)
    page_obj, total = paginar(request, trimestres)
    return render(request, 'calendarioApp/calendario.html', {
        'trimestres': page_obj.object_list,
        'trimestres_activos': list(Trimestre.objects.filter(activo=True)),
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
    })


@capability_required('gestiona_trimestres')
@role_permission_required('calendario.create')
@transaction.atomic
def crear_trimestre(request):
    if request.method == 'POST':
        bloquear_calendario()
    redireccion = redirigir_a_modal(request, 'calendario', 'Crear trimestre')
    if redireccion:
        return redireccion
    form = TrimestreForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        trimestre = form.save()
        registrar_evento('Trimestre creado', request=request, identificador_objetivo=str(trimestre.pk))
        messages.success(request, f'Trimestre {trimestre.nombre} creado.')
        return guardado_ok(request, reverse('calendario'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Guardar trimestre',
        })
    return render(request, 'calendarioApp/trimestre_form.html', {'form': form, 'titulo': 'Crear trimestre'})


@capability_required('gestiona_trimestres')
@role_permission_required('calendario.edit')
@transaction.atomic
def editar_trimestre(request, trimestre_id):
    if request.method == 'POST':
        bloquear_calendario()
    trimestre = get_object_or_404(Trimestre, pk=trimestre_id)
    redireccion = redirigir_a_modal(request, 'calendario', f'Editar trimestre: {trimestre.nombre}')
    if redireccion:
        return redireccion
    form = TrimestreForm(request.POST or None, instance=trimestre)
    if request.method == 'POST' and form.is_valid():
        trimestre = form.save()
        registrar_evento('Trimestre actualizado', request=request, identificador_objetivo=str(trimestre.pk))
        messages.success(request, f'Trimestre {trimestre.nombre} actualizado.')
        return guardado_ok(request, reverse('calendario'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Guardar cambios',
        })
    return render(request, 'calendarioApp/trimestre_form.html', {'form': form, 'titulo': 'Editar trimestre'})


@capability_required('gestiona_trimestres')
@role_permission_required('calendario.delete')
@require_POST
@transaction.atomic
def eliminar_trimestre(request, trimestre_id):
    bloquear_calendario()
    trimestre = get_object_or_404(Trimestre, pk=trimestre_id)
    trimestre.delete(user=request.user)
    registrar_evento('Trimestre eliminado (recuperable)', request=request, identificador_objetivo=str(trimestre_id))
    messages.warning(request, 'Trimestre movido a la papelera y recuperable.')
    return redirect('calendario')


@capability_required('gestiona_trimestres')
@role_permission_required('calendario.edit')
@require_POST
@transaction.atomic
def cerrar_trimestre(request, trimestre_id):
    bloquear_calendario()
    trimestre = get_object_or_404(Trimestre, pk=trimestre_id)

    if not trimestre.activo:
        messages.error(request, 'Este trimestre ya está cerrado.')
        return guardado_ok(request, reverse('calendario'))

    destinos = Trimestre.objects.filter(
        activo=True, fecha_inicio__gt=trimestre.fecha_fin,
    ).order_by('fecha_inicio', 'pk')
    destino_id = request.POST.get('trimestre_destino_id')
    if destino_id:
        try:
            destino_pk = int(destino_id)
        except ValueError:
            destino_pk = None
        destino = destinos.filter(pk=destino_pk).first()
    else:
        destino = destinos.first()

    if destino is None:
        messages.error(request, 'Selecciona un trimestre activo que empiece después del término de este trimestre.')
        return guardado_ok(request, reverse('calendario'))

    arrastrados = (
        Compromiso.objects
        .filter(trimestre=trimestre)
        .exclude(estado=Compromiso.ESTADO_REALIZADO)
        .update(trimestre=destino)
    )
    trimestre.activo = False
    trimestre.save(update_fields=['activo'])

    registrar_evento('Trimestre cerrado con arrastre', request=request, identificador_objetivo=str(trimestre_id))
    messages.success(request, f'Trimestre cerrado: {arrastrados} compromiso(s) arrastrado(s) a {destino.nombre}.')
    return redirect('calendario')
