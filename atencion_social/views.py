from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Prefetch, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from agenda_colectiva.models import Compromiso
from auditoriaApp.services import registrar_evento
from loginApp.security import filtrar_alcance_listado
from loginApp.security import aplicar_filtro_delegacion, delegacion_activa_de, delegacion_de
from rolCRUDApp.decorators import role_permission_required, user_has_role_permission
from sgr_project.busqueda import filtro_rut, prefijo_rut
from sgr_project.crypto import huella_rut, normalizar_rut
from sgr_project.modal import eliminado_ok, es_peticion_ajax, guardado_ok, respuesta_formulario
from sgr_project.paginacion import paginar
from vecinosApp.forms import VecinoForm
from vecinosApp.models import JuntaVecinal, Vecino, VecinoRutPrefijo
from .forms import AtencionSecuencialForm, CasoSocialForm, organizaciones_presididas_por
from .models import AtencionCaso, CasoSocial, CasoSocialRutPrefijo
from .services import evidencias_de_etapa, puede_editar_etapa


def _casos_visibles(request):
    """Delegado: solo los casos de su delegación. Visión global (Alcalde/admin): todos."""
    return aplicar_filtro_delegacion(request, CasoSocial.objects.all(), 'delegacion')


def _casos_filtrados(request, consulta):
    """Búsqueda en la base: nombre (texto plano), RUT completo y RUT parcial.

    El RUT parcial usa el índice ciego de prefijos del propio caso, por lo que
    también encuentra casos históricos sin vecino asociado.
    """
    casos = _casos_visibles(request).select_related('delegacion').prefetch_related('atenciones')
    return casos.filter(filtro_busqueda_casos(consulta)) if consulta else casos


def filtro_busqueda_casos(consulta):
    filtro = (
        Q(nombre_vecino__icontains=consulta)
        | Q(delegacion__nombre__icontains=consulta)
        | filtro_rut(consulta, 'rut_vecino_hash')
    )
    parcial = prefijo_rut(consulta)
    if parcial:
        longitud, huella = parcial
        filtro |= Q(pk__in=CasoSocialRutPrefijo.objects.filter(
            longitud=longitud, huella=huella,
        ).values('caso_id'))
    folio = consulta.lower().removeprefix('caso').strip().removeprefix('#').strip()
    if folio.isascii() and folio.isdigit() and len(folio) <= 18:
        filtro |= Q(pk=int(folio))
    return filtro


def _delegacion_autocompletado(request, caso_id=None):
    if caso_id is not None:
        try:
            caso_id = int(caso_id)
        except (TypeError, ValueError):
            return None
        caso = _casos_visibles(request).filter(pk=caso_id).first()
        if caso is None:
            return None
        if caso.delegacion_id:
            return caso.delegacion
    return delegacion_activa_de(request) or delegacion_de(request.user)


def _rut_enmascarado(rut):
    normalizado = normalizar_rut(rut)
    return ('•' * max(0, len(normalizado) - 1)) + normalizado[-1:]


@role_permission_required('social.view')
@require_GET
@never_cache
def sugerencias_vecinos_beneficiario(request):
    consulta = request.GET.get('q', '').strip()
    parcial = prefijo_rut(consulta)
    filtro = filtro_rut(consulta, 'rut_hash')
    if parcial:
        longitud, huella = parcial
        filtro |= Q(pk__in=VecinoRutPrefijo.objects.filter(
            longitud=longitud, huella=huella,
        ).values('vecino_id'))
    if not filtro:
        return JsonResponse({'results': []})

    delegacion = _delegacion_autocompletado(request, request.GET.get('caso_id'))
    if delegacion is None:
        return JsonResponse({'results': []})

    vecinos = Vecino.objects.filter(filtro, territorio=delegacion, estado=True).order_by('nombre', 'pk')[:10]
    return JsonResponse({
        'results': [
            {'id': vecino.pk, 'nombre': vecino.nombre, 'rut': _rut_enmascarado(vecino.rut)}
            for vecino in vecinos
        ],
    })


@role_permission_required('social.view')
@require_GET
@never_cache
def detalle_vecino_sugerido(request, vecino_id):
    delegacion = _delegacion_autocompletado(request, request.GET.get('caso_id'))
    if delegacion is None:
        return JsonResponse({'error': 'Vecino no encontrado.'}, status=404)
    vecino = Vecino.objects.filter(
        pk=vecino_id, territorio=delegacion, estado=True,
    ).first()
    if vecino is None:
        return JsonResponse({'error': 'Vecino no encontrado.'}, status=404)
    return JsonResponse(_datos_beneficiario(vecino))


def _datos_beneficiario(vecino):
    return {
        'id': vecino.pk,
        'rut': vecino.rut,
        'nombre': vecino.nombre,
        'direccion': vecino.direccion,
        'telefono': vecino.telefono,
    }


@role_permission_required('vecinos.create')
@require_POST
@never_cache
def crear_vecino_beneficiario(request, caso_id=None):
    permiso = 'social.edit' if caso_id is not None else 'social.create'
    if not user_has_role_permission(request.user, permiso):
        raise PermissionDenied
    caso = get_object_or_404(_casos_visibles(request), pk=caso_id) if caso_id is not None else None
    delegacion = (
        (caso.delegacion if caso else None)
        or delegacion_activa_de(request)
        or delegacion_de(request.user)
    )
    if delegacion is None or not delegacion.activo:
        return JsonResponse({'mensaje': 'La atención necesita una delegación activa para registrar un vecino.'}, status=400)

    datos = request.POST.copy()
    datos.update({'territorio': delegacion.pk, 'estado': 'True'})
    form = VecinoForm(datos, delegacion_fija=delegacion, permitir_delegacion=False)
    if not form.is_valid():
        return JsonResponse({'errores': {campo: list(errores) for campo, errores in form.errors.items()}}, status=400)

    vecino = form.save()
    registrar_evento('Vecino creado', request=request, identificador_objetivo=vecino.rut)
    return JsonResponse({'vecino': _datos_beneficiario(vecino)}, status=201)


@role_permission_required('social.view')
@require_GET
@never_cache
def organizaciones_presididas(request, vecino_id):
    caso_id = request.GET.get('caso_id')
    delegacion = _delegacion_autocompletado(request, caso_id)
    if delegacion is None:
        return JsonResponse({'error': 'Vecino no encontrado.'}, status=404)

    caso = None
    if caso_id:
        caso = _casos_visibles(request).filter(pk=caso_id).first()
        if caso is None:
            return JsonResponse({'error': 'Vecino no encontrado.'}, status=404)

    vecino = Vecino.objects.filter(pk=vecino_id, territorio=delegacion).first()
    if vecino is None and caso is not None:
        vecino = Vecino.objects.filter(pk=vecino_id).first()
        mismo_beneficiario = bool(
            vecino
            and (
                caso.vecino_id == vecino.pk
                or (
                    caso.vecino_id is None
                    and normalizar_rut(caso.rut_vecino) == normalizar_rut(vecino.rut)
                )
            )
        )
        if not mismo_beneficiario:
            vecino = None
    if vecino is None:
        return JsonResponse({'error': 'Vecino no encontrado.'}, status=404)

    organizaciones = organizaciones_presididas_por(vecino)
    resultados = [
        {'id': junta.pk, 'nombre': str(junta)}
        for junta in organizaciones
    ]
    if caso is not None and caso.tipo_solicitante == CasoSocial.TIPO_PRESIDENTE:
        mismo_beneficiario = (
            caso.vecino_id == vecino.pk
            or (
                caso.vecino_id is None
                and normalizar_rut(caso.rut_vecino) == normalizar_rut(vecino.rut)
            )
        )
        if (
            mismo_beneficiario
            and caso.organizacion_id
            and not organizaciones.filter(pk=caso.organizacion_id).exists()
        ):
            junta_historica = JuntaVecinal.objects.filter(pk=caso.organizacion_id).first()
            if junta_historica is not None:
                resultados.append({
                    'id': junta_historica.pk,
                    'nombre': str(junta_historica),
                    'preservada': True,
                })
    return JsonResponse({'results': resultados})


@role_permission_required('social.view')
def vista_lista_casos(request):
    consulta = request.GET.get('q', '').strip()
    page_obj, total = paginar(request, filtrar_alcance_listado(request, _casos_filtrados(request, consulta)))
    delegacion = delegacion_activa_de(request) or delegacion_de(request.user)

    parcial = es_peticion_ajax(request) and request.GET.get('social_fragmento') == '1'
    plantilla = 'atencion_social/_resultados_casos.html' if parcial else 'atencion_social/lista_casos.html'
    return render(request, plantilla, {
        'casos': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'form': CasoSocialForm(delegacion=delegacion),
        'q': consulta,
        'paginacion_en_contenido': True,
    })


@role_permission_required('social.create')
def vista_crear_caso(request):
    delegacion = delegacion_activa_de(request) or delegacion_de(request.user)
    if request.method == 'POST':
        form = CasoSocialForm(request.POST, delegacion=delegacion)
        if form.is_valid():
            caso = form.save(commit=False)
            caso.delegacion = delegacion
            caso.creado_por = request.user
            caso.save()
            messages.success(request, 'Beneficiario registrado con éxito en el sistema de Caso Social.')
            return guardado_ok(request, reverse('lista_casos'))
        if es_peticion_ajax(request):
            return respuesta_formulario(request, 'partials/modal_form_body.html', {
                'form': form, 'form_action': request.path, 'button_label': 'Guardar caso',
            })
        messages.error(request, 'Errores de validación en la creación del beneficiario.')
        return redirect('lista_casos')

    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': CasoSocialForm(delegacion=delegacion),
            'form_action': request.path, 'button_label': 'Guardar caso',
        })
    return redirect('lista_casos')


@role_permission_required('social.view')
def vista_detalle_caso(request, caso_id):
    caso = get_object_or_404(_casos_visibles(request), pk=caso_id)

    etapas = list(caso.atenciones.select_related('tipo_atencion', 'subtipo_atencion').prefetch_related(
        Prefetch('compromisos', queryset=Compromiso.objects.all(), to_attr='compromisos_activos'),
    ))
    puede_crear_agenda = (
        caso.delegacion_id is not None
        and user_has_role_permission(request.user, 'agenda.view')
        and user_has_role_permission(request.user, 'agenda.create')
    )
    for etapa in etapas:
        etapa.puede_editar = puede_editar_etapa(request.user, etapa)

    context = {
        'caso': caso,
        'etapas': etapas,
        'limite_alcanzado': caso.limite_alcanzado,
        'puede_crear_agenda': puede_crear_agenda,
        'compromiso': Compromiso.objects.filter(caso_social=caso, etapa_social__isnull=True).first(),
    }
    return render(request, 'atencion_social/detalle_caso.html', context)


@role_permission_required('social.view')
@role_permission_required('evidencias.view')
@require_GET
def vista_evidencias_etapa(request, caso_id, etapa_id):
    from ActividadesApp.views import actividades_visibles

    caso = get_object_or_404(_casos_visibles(request), pk=caso_id)
    etapa = get_object_or_404(caso.atenciones.all(), pk=etapa_id)
    compromisos = aplicar_filtro_delegacion(request, etapa.compromisos.all(), 'territorio').prefetch_related(
        'evidencias',
    ).order_by('pk')
    actividades = actividades_visibles(request, prefetch_evidencias=False).filter(
        compromiso__in=compromisos, evidencias__isnull=False,
    ).distinct().prefetch_related('evidencias')
    por_compromiso = {}
    for actividad in actividades:
        por_compromiso.setdefault(actividad.compromiso_id, []).append(actividad)
    grupos = [(compromiso, por_compromiso.get(compromiso.pk, [])) for compromiso in compromisos]
    return render(request, 'atencion_social/_evidencias_etapa.html', {
        'etapa': etapa, 'historicas': evidencias_de_etapa(etapa), 'grupos': grupos,
    })


@role_permission_required('social.edit')
def vista_editar_caso(request, caso_id):
    caso = get_object_or_404(_casos_visibles(request), pk=caso_id)
    delegacion = caso.delegacion or delegacion_activa_de(request) or delegacion_de(request.user)
    form = CasoSocialForm(request.POST or None, instance=caso, delegacion=delegacion)
    if request.method == 'POST' and form.is_valid():
        caso = form.save(commit=False)
        if caso.delegacion_id is None and caso.vecino_id:
            caso.delegacion = caso.vecino.territorio
        caso.save()
        messages.success(request, 'Caso social actualizado correctamente.')
        return guardado_ok(request, reverse('detalle_caso', kwargs={'caso_id': caso.pk}))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar cambios',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Editar caso: {caso.nombre_vecino}',
        'description': 'Actualiza los datos de contacto del caso social.',
        'button_label': 'Guardar cambios',
        'secondary_url': 'detalle_caso',
        'secondary_url_args': [caso.pk],
        'secondary_label': 'Volver al caso',
    })


def _destino_etapa(request, etapa, abrir_agenda):
    if abrir_agenda:
        return guardado_ok(request, f"{reverse('tubo_tablero')}?etapa={etapa.pk}")
    return guardado_ok(request, reverse('detalle_caso', args=[etapa.caso_id]))


def _validar_ingreso_agenda(request, caso, form):
    if not caso.delegacion_id:
        form.add_error('ingresa_tubo', 'Asigna una delegación al caso antes de ingresar al tubo de trabajo.')
    elif not all(user_has_role_permission(request.user, permiso) for permiso in ('agenda.view', 'agenda.create')):
        form.add_error('ingresa_tubo', 'Necesitas permiso para crear compromisos en la agenda.')


@role_permission_required('social.edit')
@transaction.atomic
def vista_agregar_atencion(request, caso_id):
    casos = _casos_visibles(request)
    if request.method == 'POST':
        casos = casos.select_for_update()
    caso = get_object_or_404(casos, pk=caso_id)
    form = AtencionSecuencialForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        abrir_agenda = form.cleaned_data['ingresa_tubo']
        if abrir_agenda:
            _validar_ingreso_agenda(request, caso, form)
        if caso.limite_alcanzado:
            form.add_error(None, 'Este caso social ya ha agotado el límite de 3 gestiones permitidas.')
        if not form.errors:
            etapa = form.save(commit=False)
            etapa.caso = caso
            etapa.etapa = caso.total_atenciones + 1
            etapa.fecha = timezone.localdate()
            etapa.registrado_por = request.user
            etapa.ingresa_tubo = False
            etapa.save()
            messages.success(request, 'Gestión social guardada en el historial.')
            return _destino_etapa(request, etapa, abrir_agenda)

    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar gestión',
        })
    if request.method == 'POST':
        messages.error(request, 'Error de validación al agregar atención.')
    return redirect('detalle_caso', caso_id=caso.pk)


@role_permission_required('social.edit')
@transaction.atomic
def vista_editar_etapa(request, caso_id, etapa_id):
    casos = _casos_visibles(request)
    if request.method == 'POST':
        casos = casos.select_for_update()
    caso = get_object_or_404(casos, pk=caso_id)
    etapa = get_object_or_404(caso.atenciones.all(), pk=etapa_id)
    if not puede_editar_etapa(request.user, etapa):
        raise PermissionDenied
    vinculada = etapa.compromisos.exists()
    form = AtencionSecuencialForm(
        request.POST or None, instance=etapa, vinculada=vinculada,
    )
    if request.method == 'POST' and form.is_valid():
        abrir_agenda = form.cleaned_data.get('crear_compromiso', False) if vinculada else form.cleaned_data['ingresa_tubo']
        if abrir_agenda:
            _validar_ingreso_agenda(request, caso, form)
        if not form.errors:
            etapa = form.save(commit=False)
            etapa.ingresa_tubo = vinculada
            etapa.save()
            registrar_evento('Etapa de atención social editada', request=request, identificador_objetivo=str(etapa.pk))
            return _destino_etapa(request, etapa, abrir_agenda)

    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar cambios',
        }, ok=request.method == 'GET')
    return render(request, 'atencion_social/editar_etapa.html', {
        'form': form, 'caso': caso, 'etapa': etapa,
    })


@role_permission_required('social.delete')
@require_POST
def vista_eliminar_caso(request, caso_id):
    caso = get_object_or_404(_casos_visibles(request), pk=caso_id)
    caso.delete(user=request.user)
    registrar_evento('Caso social eliminado (recuperable)', request=request, identificador_objetivo=str(caso_id))
    messages.warning(request, f'Caso social ID {caso_id} movido a la papelera y recuperable.')
    return eliminado_ok(request, reverse('lista_casos'), f'Caso social ID {caso_id} movido a la papelera.')
