import logging
from uuid import uuid4

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import DatabaseError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from auditoriaApp.services import registrar_evento
from rolCRUDApp.decorators import role_permission_required
from sgr_project.modal import (
    eliminado_ok, es_peticion_ajax, guardado_ok, redirigir_a_modal, respuesta_formulario,
)
from sgr_project.paginacion import paginar
from .forms import CalificacionForm, CargaMasivaForm
from .models import FACTORES, CalificacionTributaria
from .services import MAX_FILAS_CSV, aplicar_fila, parse_csv, validar_fila

PLANTILLA_FORM = 'partials/modal_form_body.html'
CLAVE_PREVIEW = 'calificaciones_preview'
logger = logging.getLogger(__name__)


def _visibles(request):
    return CalificacionTributaria.objects.select_related('creado_por').all()


@role_permission_required('calificaciones.view')
def calificaciones_lista(request):
    consulta = request.GET.get('q', '').strip()
    mercado = request.GET.get('mercado', '').strip()
    origen = request.GET.get('origen', '').strip()
    ejercicio = request.GET.get('ejercicio', '').strip()

    calificaciones = _visibles(request)
    if consulta:
        calificaciones = calificaciones.filter(
            Q(instrumento__icontains=consulta) | Q(descripcion__icontains=consulta),
        )
    if mercado:
        calificaciones = calificaciones.filter(mercado=mercado)
    if origen:
        calificaciones = calificaciones.filter(origen=origen)
    if ejercicio.isdigit():
        calificaciones = calificaciones.filter(ejercicio=int(ejercicio))

    page_obj, total = paginar(request, calificaciones)
    anios = CalificacionTributaria.objects.values_list('ejercicio', flat=True).distinct().order_by('-ejercicio')
    return render(request, 'calificacionesApp/lista.html', {
        'calificaciones': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
        'mercado': mercado,
        'origen': origen,
        'ejercicio': ejercicio,
        'mercados': CalificacionTributaria.MERCADOS,
        'origenes': CalificacionTributaria.ORIGENES,
        'anios': anios,
    })


def _contexto_manual(form):
    return {
        'form': form,
        'form_action': None,
        'button_label': 'Guardar calificación',
    }


@role_permission_required('calificaciones.create')
def crear_calificacion(request):
    redireccion = redirigir_a_modal(request, 'calificaciones_lista', 'Nueva calificación tributaria')
    if redireccion:
        return redireccion
    if request.method == 'POST':
        form = CalificacionForm(request.POST)
        if form.is_valid():
            if 'calcular' in request.POST:
                objeto = form.save(commit=False)
                objeto.calcular_factores()
                for i in FACTORES:
                    form.fields[f'factor_{i}'].initial = objeto.factores.get(str(i), 0)
                messages.info(request, 'Factores calculados desde los montos. Revisa y guarda.')
            else:
                objeto = form.save(commit=False)
                objeto.creado_por = request.user
                objeto.fuente = CalificacionTributaria.FUENTE_MANUAL
                objeto.origen = CalificacionTributaria.ORIGEN_CORREDOR
                objeto.es_local = True
                objeto.save()
                registrar_evento('Calificación tributaria creada', request=request, identificador_objetivo=objeto.llave)
                messages.success(request, 'Calificación tributaria registrada correctamente.')
                return guardado_ok(request, reverse('calificaciones_lista'))
        if es_peticion_ajax(request):
            return respuesta_formulario(request, PLANTILLA_FORM, {
                'form': form, 'form_action': request.path, 'button_label': 'Guardar calificación',
            })
        return render(request, 'calificacionesApp/lista.html', _contexto_manual(form))

    form = CalificacionForm()
    if es_peticion_ajax(request):
        return respuesta_formulario(request, PLANTILLA_FORM, {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar calificación',
        })
    return redirect('calificaciones_lista')


@role_permission_required('calificaciones.edit')
def editar_calificacion(request, calificacion_id):
    calificacion = get_object_or_404(_visibles(request), pk=calificacion_id)
    redireccion = redirigir_a_modal(request, 'calificaciones_lista', f'Editar calificación #{calificacion.pk}')
    if redireccion:
        return redireccion
    anterior = f'{calificacion.mercado} #{calificacion.secuencia_evento}'
    if request.method == 'POST':
        form = CalificacionForm(request.POST, instance=calificacion)
        if form.is_valid():
            if 'calcular' in request.POST:
                objeto = form.save(commit=False)
                objeto.calcular_factores()
                for i in FACTORES:
                    form.fields[f'factor_{i}'].initial = objeto.factores.get(str(i), 0)
                messages.info(request, 'Factores recalculados desde los montos. Revisa y guarda.')
            else:
                objeto = form.save()
                registrar_evento(
                    'Calificación tributaria modificada', request=request,
                    identificador_objetivo=objeto.llave, valor_antiguo=anterior,
                    valor_nuevo=f'{objeto.mercado} #{objeto.secuencia_evento}',
                )
                messages.success(request, 'Calificación tributaria actualizada correctamente.')
                return guardado_ok(request, reverse('calificaciones_lista'))
        if es_peticion_ajax(request):
            return respuesta_formulario(request, PLANTILLA_FORM, {
                'form': form, 'form_action': request.path, 'button_label': 'Guardar cambios',
            })
        return render(request, 'calificacionesApp/lista.html', _contexto_manual(form))

    form = CalificacionForm(instance=calificacion)
    if es_peticion_ajax(request):
        return respuesta_formulario(request, PLANTILLA_FORM, {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar cambios',
        })
    return redirect('calificaciones_lista')


@role_permission_required('calificaciones.delete')
@require_POST
def eliminar_calificacion(request, calificacion_id):
    calificacion = get_object_or_404(_visibles(request), pk=calificacion_id)
    llave = calificacion.llave
    calificacion.delete(user=request.user)
    registrar_evento('Calificación tributaria eliminada (recuperable)', request=request, identificador_objetivo=llave, valor_antiguo=llave)
    messages.warning(request, 'Calificación tributaria movida a la papelera y recuperable.')
    return eliminado_ok(request, reverse('calificaciones_lista'), 'Calificación tributaria movida a la papelera.')


@role_permission_required('calificaciones.create')
def carga_masiva(request):
    if request.method == 'POST' and request.POST.get('confirmar') == '1':
        vista_previa = request.session.get(CLAVE_PREVIEW)
        if not isinstance(vista_previa, dict) or vista_previa['token'] != request.POST.get('token'):
            messages.error(request, 'La vista previa ya no está disponible. Vuelve a cargar el archivo.')
            return redirect('carga_masiva')

        request.session.pop(CLAVE_PREVIEW)
        filas = vista_previa['filas']
        origen = vista_previa['origen']
        if not filas or len(filas) > MAX_FILAS_CSV or any(validar_fila(fila, origen) for fila in filas):
            messages.error(request, 'El archivo contiene errores. Corrígelo y vuelve a cargarlo.')
            return redirect('carga_masiva')

        creados = actualizados = 0
        try:
            with transaction.atomic():
                for fila in filas:
                    _, creado = aplicar_fila(fila, request.user, origen=origen)
                    creados += int(creado)
                    actualizados += int(not creado)
                registrar_evento(
                    'Carga masiva de calificaciones', request=request,
                    valor_nuevo=f'{creados} creadas, {actualizados} actualizadas',
                )
        except (DatabaseError, ValidationError):
            logger.exception('Error al guardar el lote de calificaciones')
            messages.error(request, 'No se guardó ninguna fila. Vuelve a cargar el archivo e inténtalo de nuevo.')
            return redirect('carga_masiva')

        messages.success(request, f'Carga completada: {creados} creadas y {actualizados} actualizadas.')
        return redirect('calificaciones_lista')

    contexto = {'max_filas': MAX_FILAS_CSV}
    if request.method == 'POST':
        request.session.pop(CLAVE_PREVIEW, None)
        form = CargaMasivaForm(request.POST, request.FILES)
        if form.is_valid():
            filas, errores = parse_csv(form.cleaned_data['archivo'].read())
            for error in errores:
                form.add_error('archivo', error)
            invalidas = sum(1 for fila in filas if not fila['valida'])
            if filas and not invalidas:
                token = uuid4().hex
                request.session[CLAVE_PREVIEW] = {
                    'token': token, 'filas': filas, 'origen': form.cleaned_data['origen'],
                }
                contexto['token'] = token
            contexto.update(filas=filas, validas=len(filas) - invalidas, invalidas=invalidas)
    else:
        form = CargaMasivaForm()
    return render(request, 'calificacionesApp/carga.html', {**contexto, 'form': form})
