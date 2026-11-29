import os
import uuid
from datetime import date, timedelta

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from agenda_colectiva.models import Compromiso
from auditoriaApp.services import registrar_evento
from evidenciasApp.models import Evidencia
from loginApp.security import aplicar_filtro_delegacion, delegacion_activa_de, delegacion_de
from rolCRUDApp.decorators import role_permission_required, user_has_role_permission
from sgr_project.busqueda import filtro_rut, prefijo_rut
from sgr_project.crypto import huella_rut, normalizar_rut
from sgr_project.modal import eliminado_ok, es_peticion_ajax, guardado_ok, respuesta_formulario
from sgr_project.paginacion import paginar
from sgr_project.utils import nombre_de_usuario
from vecinosApp.forms import VecinoForm
from vecinosApp.models import JuntaVecinal, Vecino, VecinoRutPrefijo
from .forms import AtencionSecuencialForm, CasoSocialForm, organizaciones_presididas_por
from .models import CasoSocial, CasoSocialRutPrefijo


def _casos_visibles(request):
    """Delegado: solo los casos de su delegación. Visión global (Alcalde/admin): todos."""
    return aplicar_filtro_delegacion(request, CasoSocial.objects.all(), 'delegacion')


def _casos_filtrados(request, consulta):
    """Búsqueda en la base: nombre (texto plano), RUT completo y RUT parcial.

    El RUT parcial usa el índice ciego de prefijos del propio caso, por lo que
    también encuentra casos históricos sin vecino asociado.
    """
    casos = _casos_visibles(request).prefetch_related('atenciones')
    if consulta:
        filtro = (
            Q(nombre_vecino__icontains=consulta)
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
        casos = casos.filter(filtro)
    return casos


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
    page_obj, total = paginar(request, _casos_filtrados(request, consulta))
    delegacion = delegacion_activa_de(request) or delegacion_de(request.user)

    return render(request, 'atencion_social/lista_casos.html', {
        'casos': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'form': CasoSocialForm(delegacion=delegacion),
        'q': consulta,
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


def _compromiso_del_caso(caso):
    return Compromiso.objects.filter(caso_social=caso).order_by('id').first()


def _crear_compromiso_desde_caso(request, caso, atencion):
    """Ingresa la gestión al tubo de trabajo creando el compromiso vecinal (RF-016)."""
    if caso.delegacion_id is None:
        messages.warning(request, 'No se ingresó al tubo: el caso no tiene delegación asignada.')
        return None
    return Compromiso.objects.create(
        vecino=caso.nombre_vecino,
        telefono=caso.telefono,
        territorio=caso.delegacion,
        descripcion=f'[Atención social] {atencion.servicio}',
        estado=Compromiso.ESTADO_INGRESADO,
        fecha_compromiso=date.today() + timedelta(days=3),
        responsable=request.user,
        creado_por=request.user,
        caso_social=caso,
    )


def _guardar_evidencia_adjunta(request, archivo, caso):
    """Guarda la imagen adjunta como evidencia pendiente de validación."""
    extension = os.path.splitext(archivo.name)[1].lower()
    nombre_archivo = f'evidencia_{int(timezone.now().timestamp())}_{uuid.uuid4().hex[:8]}{extension}'
    carpeta = os.path.join(settings.MEDIA_ROOT, 'evidencias', 'pendientes')
    os.makedirs(carpeta, exist_ok=True)
    with open(os.path.join(carpeta, nombre_archivo), 'wb+') as destino:
        for chunk in archivo.chunks():
            destino.write(chunk)
    return Evidencia.objects.create(
        titulo=f'Atención social — {caso.nombre_vecino}',
        responsable=nombre_de_usuario(request.user),
        subido_por=request.user,
        delegacion=caso.delegacion,
        imagen=f'evidencias/pendientes/{nombre_archivo}',
        estado=Evidencia.ESTADO_PENDIENTE,
    )


@role_permission_required('social.view')
def vista_detalle_caso(request, caso_id):
    caso = get_object_or_404(_casos_visibles(request), pk=caso_id)

    context = {
        'caso': caso,
        'limite_alcanzado': caso.limite_alcanzado,
        'form_atencion': AtencionSecuencialForm(),
        'compromiso': _compromiso_del_caso(caso),
    }
    return render(request, 'atencion_social/detalle_caso.html', context)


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


@role_permission_required('social.edit')
def vista_agregar_atencion(request, caso_id):
    caso = get_object_or_404(_casos_visibles(request), pk=caso_id)
    if request.method == 'POST':
        form = AtencionSecuencialForm(request.POST, request.FILES)
        if form.is_valid():
            if caso.limite_alcanzado:
                # Límite técnico absoluto exigido por la regla oficial (máximo 3 etapas)
                form.add_error(None, 'Este caso social ya ha agotado el límite de 3 gestiones permitidas.')
            else:
                atencion = form.save(commit=False)
                atencion.caso = caso
                atencion.etapa = caso.total_atenciones + 1
                atencion.fecha = date.today()
                atencion.registrado_por = request.user
                archivo = form.cleaned_data.get('evidencia_archivo')
                if archivo is not None:
                    atencion.evidencia = _guardar_evidencia_adjunta(request, archivo, caso)
                atencion.save()

                if atencion.ingresa_tubo:
                    compromiso = _compromiso_del_caso(caso) or _crear_compromiso_desde_caso(request, caso, atencion)
                    if compromiso is not None:
                        messages.info(
                            request,
                            f'La gestión ingresó al tubo de trabajo: sigue el compromiso #{compromiso.pk} '
                            'en la agenda colectiva.',
                        )
                messages.success(request, 'Gestión social secuencial guardada con éxito en el historial.')
                return guardado_ok(request, reverse('detalle_caso', kwargs={'caso_id': caso.pk}))
        if es_peticion_ajax(request):
            return respuesta_formulario(request, 'partials/modal_form_body.html', {
                'form': form,
                'form_action': request.path,
                'button_label': 'Guardar gestión',
                'form_enctype': 'multipart/form-data',
            })
        messages.error(request, 'Error de validación al agregar atención.')
        return redirect('detalle_caso', caso_id=caso.pk)

    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': AtencionSecuencialForm(),
            'form_action': request.path,
            'button_label': 'Guardar gestión',
            'form_enctype': 'multipart/form-data',
        })
    return redirect('detalle_caso', caso_id=caso.pk)


@role_permission_required('social.delete')
@require_POST
def vista_eliminar_caso(request, caso_id):
    caso = get_object_or_404(_casos_visibles(request), pk=caso_id)
    caso.delete(user=request.user)
    registrar_evento('Caso social eliminado (recuperable)', request=request, identificador_objetivo=str(caso_id))
    messages.warning(request, f'Caso social ID {caso_id} movido a la papelera y recuperable.')
    return eliminado_ok(request, reverse('lista_casos'), f'Caso social ID {caso_id} movido a la papelera.')
