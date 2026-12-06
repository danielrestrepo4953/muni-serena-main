from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.template.loader import render_to_string
from django.views.decorators.http import require_POST

from agenda_colectiva.models import Compromiso
from auditoriaApp.services import registrar_evento
from loginApp.security import aplicar_filtro_delegacion
from rolCRUDApp.decorators import role_permission_required
from sgr_project.modal import (
    es_peticion_ajax, guardado_ok, redirigir_a_modal, respuesta_formulario, url_fragmento,
)
from sgr_project.paginacion import paginar
from .forms import CartaForm
from .models import Carta
from .services import (
    crear_compromiso_automatico,
    eliminar_compromiso_automatico,
    sincronizar_compromiso_automatico,
    validar_eliminacion_compromiso_automatico,
)


CONFIRMAR_ELIMINACION_AUTO = 'confirmar_eliminacion_compromiso_auto'


def _guardar_carta(
    form, request, compromiso_anterior=None, compromiso_anterior_id=None,
    compromiso_anterior_auto=False, responsable_anterior_id=None,
    territorio_anterior_id=None,
):
    carta = form.save(commit=False)
    mantener_auto = bool(
        compromiso_anterior_auto
        and form.cleaned_data['compromiso'] is not None
        and form.cleaned_data['compromiso'].pk == compromiso_anterior_id
    )
    compromiso = form.cleaned_data['compromiso']
    if compromiso is None:
        compromiso = crear_compromiso_automatico(carta, user=request.user)
        carta.compromiso_creado_automaticamente = True
    else:
        compromiso_bloqueado = Compromiso.objects.select_for_update().filter(
            pk=compromiso.pk,
            tipo_tubo='Cartas',
        ).first()
        cartas_asociadas = Carta.objects.filter(compromiso_id=compromiso.pk)
        if carta.pk:
            cartas_asociadas = cartas_asociadas.exclude(pk=carta.pk)
        if compromiso_bloqueado is None or cartas_asociadas.exists():
            raise ValidationError(
                'El compromiso seleccionado ya está asociado a otra carta o no pertenece '
                'al tubo Cartas. Selecciona otro compromiso.'
            )
        carta.compromiso_creado_automaticamente = mantener_auto
    reemplaza_auto = bool(
        compromiso_anterior_auto
        and compromiso_anterior_id != compromiso.pk
    )
    sincroniza_auto = bool(
        compromiso_anterior_auto
        and compromiso_anterior_id == compromiso.pk
    )
    if reemplaza_auto:
        validar_eliminacion_compromiso_automatico(compromiso_anterior)
    carta.compromiso = compromiso
    carta.save()
    form.save_m2m()

    if sincroniza_auto:
        sincronizar_compromiso_automatico(
            compromiso,
            carta,
            cambio_contexto=(
                responsable_anterior_id != carta.responsable_id
                or territorio_anterior_id != carta.territorio_id
            ),
        )
    if reemplaza_auto:
        eliminar_compromiso_automatico(
            compromiso_anterior,
            carta,
            request=request,
        )
    creo_compromiso = carta.compromiso_creado_automaticamente and (
        compromiso_anterior_id != compromiso.pk
    )
    return carta, creo_compromiso


def _cartas_visibles(request, incluir_relaciones=True):
    cartas = Carta.objects.all()
    if incluir_relaciones:
        cartas = cartas.select_related('territorio', 'responsable', 'compromiso')
    return aplicar_filtro_delegacion(
        request,
        cartas,
        'territorio',
    )


def _cartas_filtradas(request, consulta):
    cartas = _cartas_visibles(request)
    if consulta:
        cartas = cartas.filter(
            Q(codigo__icontains=consulta)
            | Q(remitente__icontains=consulta)
            | Q(asunto__icontains=consulta)
            | Q(dirigida_a__icontains=consulta)
            | Q(estado__icontains=consulta)
            | Q(territorio__nombre__icontains=consulta)
            | Q(compromiso__vecino__icontains=consulta)
        )
    return cartas


def _destino_cartas(request):
    referer = request.META.get('HTTP_REFERER', '')
    if referer and url_has_allowed_host_and_scheme(
        referer, {request.get_host()}, require_https=request.is_secure(),
    ):
        return referer
    return reverse('lista_cartas')


@role_permission_required('cartas.view')
def lista_cartas(request):
    consulta = request.GET.get('q', '').strip()
    page_obj, total = paginar(request, _cartas_filtradas(request, consulta))
    return render(request, 'correspondenciaApp/lista_cartas.html', {
        'cartas': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
    })


@role_permission_required('cartas.view')
def cartas_kanban(request):
    consulta = request.GET.get('q', '').strip()
    cartas = list(_cartas_filtradas(request, consulta))
    columnas = [
        (estado, [carta for carta in cartas if carta.estado == estado])
        for estado, _ in Carta.ESTADOS
    ]
    contexto = {
        'columnas': columnas,
        'q': consulta,
        'total': len(cartas),
        'url_fragmento_cartas': url_fragmento(request),
    }
    if request.GET.get('fragmento') == '1':
        return render(request, 'correspondenciaApp/_columnas_cartas.html', contexto)
    return render(request, 'correspondenciaApp/kanban_cartas.html', contexto)


@role_permission_required('cartas.edit')
@require_POST
def cambiar_estado_carta(request, carta_id):
    with transaction.atomic():
        carta = _cartas_visibles(request).select_for_update().filter(pk=carta_id).first()
        if carta is None:
            return JsonResponse({'error': 'Carta no encontrada.'}, status=404)

        nuevo_estado = request.POST.get('estado')
        if nuevo_estado not in dict(Carta.ESTADOS):
            return JsonResponse({'error': 'Estado no válido.'}, status=400)
        if nuevo_estado == carta.estado:
            return JsonResponse({'error': 'La carta ya se encuentra en ese estado.'}, status=400)

        estado_anterior = carta.estado
        carta.estado = nuevo_estado
        carta.save(update_fields=['estado'])
        registrar_evento(
            'Cambio de estado de carta',
            request=request,
            identificador_objetivo=str(carta.pk),
            valor_antiguo=estado_anterior,
            valor_nuevo=nuevo_estado,
        )

        consulta = request.GET.get('q', '').strip()
        coincide_busqueda = _cartas_filtradas(request, consulta).filter(pk=carta.pk).exists()
        tarjeta_html = (
            render_to_string(
                'correspondenciaApp/_kanban_carta.html',
                {'carta': carta},
                request=request,
            )
            if coincide_busqueda else ''
        )
        return JsonResponse({
            'estado': carta.estado,
            'fecha_respuesta': carta.fecha_respuesta.isoformat() if carta.fecha_respuesta else '',
            'html': tarjeta_html,
        })


@role_permission_required('cartas.create')
def crear_carta(request):
    redireccion = redirigir_a_modal(request, 'lista_cartas', 'Registrar carta')
    if redireccion:
        return redireccion
    form = CartaForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                carta, creo_compromiso = _guardar_carta(form, request)
                registrar_evento(
                    'Carta registrada',
                    request=request,
                    identificador_objetivo=str(carta.pk),
                )
                if creo_compromiso:
                    registrar_evento(
                        'Compromiso automático de carta creado',
                        request=request,
                        identificador_objetivo=str(carta.compromiso_id),
                        valor_nuevo=f'Carta {carta.codigo} · COMP-{carta.compromiso_id}',
                    )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, f'Carta {carta.codigo} registrada correctamente.')
            return guardado_ok(request, _destino_cartas(request))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Registrar carta',
            'form_enctype': 'multipart/form-data',
        })
    return render(request, 'correspondenciaApp/carta_form.html', {
        'form': form,
        'titulo': 'Registrar carta',
        'compromiso_original_id': '',
        'compromiso_original_automatico': False,
        'territorio_original_id': '',
        'mostrar_compromiso_automatico': False,
    })


@role_permission_required('cartas.edit')
def editar_carta(request, carta_id):
    redireccion = redirigir_a_modal(request, 'lista_cartas', f'Editar carta #{carta_id}')
    if redireccion:
        return redireccion
    if request.method == 'POST':
        try:
            with transaction.atomic():
                carta = get_object_or_404(
                    _cartas_visibles(request, incluir_relaciones=False).select_for_update(),
                    pk=carta_id,
                )
                compromiso_anterior = carta.compromiso
                compromiso_anterior_id = carta.compromiso_id
                compromiso_anterior_auto = carta.compromiso_creado_automaticamente
                territorio_anterior_id = carta.territorio_id or ''
                responsable_anterior_id = carta.responsable_id
                form = CartaForm(request.POST, request.FILES or None, instance=carta)
                guardada = False
                if form.is_valid():
                    compromiso_seleccionado = form.cleaned_data['compromiso']
                    cambia_auto = (
                        compromiso_anterior_auto
                        and (
                            compromiso_seleccionado is None
                            or compromiso_seleccionado.pk != compromiso_anterior_id
                        )
                    )
                    if cambia_auto and request.POST.get(CONFIRMAR_ELIMINACION_AUTO) != '1':
                        form.add_error(
                            None,
                            'Confirma en SweetAlert2 el cambio para eliminar el compromiso '
                            'creado automáticamente para esta carta.',
                        )
                    else:
                        carta, creo_compromiso = _guardar_carta(
                            form,
                            request,
                            compromiso_anterior=compromiso_anterior,
                            compromiso_anterior_id=compromiso_anterior_id,
                            compromiso_anterior_auto=compromiso_anterior_auto,
                            responsable_anterior_id=responsable_anterior_id,
                            territorio_anterior_id=territorio_anterior_id,
                        )
                        registrar_evento(
                            'Carta actualizada',
                            request=request,
                            identificador_objetivo=str(carta.pk),
                        )
                        if creo_compromiso:
                            registrar_evento(
                                'Compromiso automático de carta creado',
                                request=request,
                                identificador_objetivo=str(carta.compromiso_id),
                                valor_nuevo=f'Carta {carta.codigo} · COMP-{carta.compromiso_id}',
                            )
                        guardada = True
        except ValidationError as error:
            form.add_error(None, error)
            guardada = False
        if guardada:
            messages.success(request, f'Carta {carta.codigo} actualizada.')
            return guardado_ok(request, _destino_cartas(request))
    else:
        carta = get_object_or_404(_cartas_visibles(request), pk=carta_id)
        compromiso_anterior = carta.compromiso
        compromiso_anterior_id = carta.compromiso_id
        compromiso_anterior_auto = carta.compromiso_creado_automaticamente
        territorio_anterior_id = carta.territorio_id or ''
        form = CartaForm(instance=carta)
    contexto = {
        'form': form,
        'titulo': 'Editar carta',
        'compromiso_original_id': compromiso_anterior_id,
        'compromiso_original_automatico': compromiso_anterior_auto,
        'territorio_original_id': territorio_anterior_id,
        'mostrar_compromiso_automatico': (
            compromiso_anterior_auto
            and (
                not form.is_bound
                or str(form['compromiso'].value() or '') == str(compromiso_anterior_id)
            )
        ),
    }
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Guardar cambios',
            'form_enctype': 'multipart/form-data',
        })
    return render(request, 'correspondenciaApp/carta_form.html', contexto)


@role_permission_required('cartas.delete')
@require_POST
def eliminar_carta(request, carta_id):
    try:
        with transaction.atomic():
            carta = get_object_or_404(
                _cartas_visibles(request, incluir_relaciones=False).select_for_update(),
                pk=carta_id,
            )
            compromiso_automatico = (
                carta.compromiso
                if carta.compromiso_creado_automaticamente else None
            )
            carta.delete(user=request.user)
            if compromiso_automatico is not None:
                eliminar_compromiso_automatico(
                    compromiso_automatico,
                    carta,
                    request=request,
                )
            registrar_evento(
                'Carta eliminada',
                request=request,
                identificador_objetivo=str(carta_id),
            )
    except ValidationError as error:
        messages.error(request, str(error))
        return redirect('lista_cartas')
    messages.warning(request, 'Carta eliminada.')
    return redirect('lista_cartas')
