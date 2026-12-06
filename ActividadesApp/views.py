from django.core.exceptions import PermissionDenied
from django import forms
from django.contrib import messages
from django.db import transaction
from django.db.models import F, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from agenda_colectiva.models import Compromiso
from auditoriaApp.services import registrar_evento
from configurarMetasApp.models import Periodo, periodo_vigente
from ficha_desempeno.models import Funcionario
from loginApp.security import filtrar_alcance_listado
from loginApp.security import aplicar_filtro_delegacion, delegacion_activa_de, delegacion_de, es_vision_global
from rolCRUDApp.decorators import (
    capability_required,
    role_permission_required,
    user_has_capability,
    user_has_role_permission,
)
from sgr_project.forms import SgrForm
from sgr_project.modal import eliminado_ok, guardado_ok, redirigir_a_modal, respuesta_formulario
from sgr_project.paginacion import paginar
from vecinosApp.models import Vecino

from .forms import ActividadForm
from .models import (
    Actividad,
    VerificacionActividad,
    actividad_en_periodo_cerrado,
    periodo_de_actividad,
    programacion_de_actividad,
)


class VerificacionActividadForm(SgrForm):
    estado = forms.ChoiceField(
        label='Resultado de la verificación',
        choices=Actividad.ESTADOS,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    observacion = forms.CharField(
        label='Observación',
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
    )


def _tiene_vision_delegacion(user):
    """La delegación se ve con visión global, capacidad de verificación o mando territorial."""
    return (
        es_vision_global(user)
        or user_has_capability(user, 'valida_evidencias')
        or (
            user_has_role_permission(user, 'actividades.edit')
            and user_has_role_permission(user, 'delegaciones.view')
        )
    )


def actividades_visibles(request, prefetch_evidencias=True):
    actividades = Actividad.objects.select_related(
        'funcionario', 'delegacion', 'vecino', 'funcionario__delegacion', 'funcionario__cuenta', 'cuenta', 'item', 'item__item_meta',
        'item__programacion', 'item__programacion__periodo', 'item__programacion__instancia',
        'item__item_meta__periodo', 'compromiso',
    ).filter(
        Q(compromiso__isnull=True) | Q(compromiso__eliminado=False),
    )
    if prefetch_evidencias:
        actividades = actividades.prefetch_related('evidencias')

    if _tiene_vision_delegacion(request.user):
        return aplicar_filtro_delegacion(request, actividades, 'delegacion')

    from ficha_desempeno.models import Funcionario

    funcionarios = Funcionario.objects.filter(cuenta=request.user).select_related('delegacion')
    filtro_actual = Q(pk__in=[])
    for funcionario in funcionarios:
        periodo = periodo_vigente(delegacion=funcionario.delegacion)
        if periodo is None:
            continue
        programacion = getattr(periodo, 'programacion', None)
        if programacion is not None:
            filtro_periodo = Q(item__programacion_id=programacion.pk)
        else:
            filtro_periodo = Q(item__item_meta__periodo_id=periodo.pk)

        if programacion is not None:
            inicio = programacion.inicio_real or programacion.fecha_inicio
            termino = programacion.fecha_fin
        else:
            inicio = periodo.fecha_inicio
            termino = periodo.fecha_fin
        if inicio is not None and termino is not None:
            filtro_periodo |= Q(item__isnull=True, fecha__range=(inicio, termino))
        filtro_actual |= Q(funcionario_id=funcionario.pk) & filtro_periodo

    return actividades.filter(filtro_actual)


def _asociar_rut_vecino(actividades):
    """Agrega el RUT del vecino registrado que coincide por nombre y delegación."""
    import re
    import unicodedata


    def clave(valor):
        texto = unicodedata.normalize('NFKD', str(valor or '')).encode('ascii', 'ignore').decode()
        return re.sub(r'\s+', ' ', texto).strip().lower()

    delegaciones = {
        actividad.delegacion_id
        for actividad in actividades
        if actividad.delegacion_id
    }
    indice = {
        (clave(vecino['nombre']), vecino['territorio_id']): vecino['rut']
        for vecino in Vecino.objects.filter(
            territorio_id__in=delegaciones,
        ).values('nombre', 'rut', 'territorio_id')
    }
    for actividad in actividades:
        actividad.vecino_rut = actividad.vecino.rut if actividad.vecino_id else indice.get(
            (clave(actividad.contacto), actividad.delegacion_id), '',
        )


@role_permission_required('actividades.view')
def actividades_lista(request):
    vision_delegacion = _tiene_vision_delegacion(request.user)
    consulta = request.GET.get('q', '').strip()
    periodo_id = request.GET.get('periodo', '').strip()
    actividades = filtrar_alcance_listado(request, actividades_visibles(request), 'delegacion')
    if vision_delegacion and periodo_id.isdigit():
        actividades = actividades.filter(
            Q(item__item_meta__periodo_id=periodo_id)
            | Q(item__programacion__periodo_id=periodo_id)
        )
    if consulta:
        actividades = actividades.filter(
            Q(delegacion__nombre__icontains=consulta)
            | Q(descripcion__icontains=consulta)
            | Q(contacto__icontains=consulta)
            | Q(codigo_evidencia__icontains=consulta)
            | Q(estado__icontains=consulta)
            | Q(funcionario__nombre__icontains=consulta)
            | Q(cuenta__username__icontains=consulta)
            | Q(cuenta__email__icontains=consulta)
            | Q(item__nombre__icontains=consulta)
            | Q(compromiso__vecino__icontains=consulta)
        )
    page_obj, total = paginar(request, actividades)
    puede_verificar = user_has_capability(request.user, 'valida_evidencias')
    puede_verificar_periodo_cerrado = user_has_role_permission(
        request.user, 'actividades.verify_closed_period',
    )
    for actividad in page_obj.object_list:
        actividad.periodo_cerrado = actividad_en_periodo_cerrado(actividad)
        actividad.mostrar_accion_verificar = puede_verificar and (
            not actividad.periodo_cerrado or puede_verificar_periodo_cerrado
        )
        actividad.periodo_asociado = periodo_de_actividad(actividad)
        actividad.programacion_asociada = (
            programacion_de_actividad(actividad)
            or getattr(actividad.periodo_asociado, 'programacion', None)
        )
    _asociar_rut_vecino(page_obj.object_list)
    return render(request, 'ActividadesApp/actividades_lista.html', {
        'actividades': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
        'periodo_actual': periodo_id if vision_delegacion else '',
        'periodos': Periodo.objects.order_by('-creado_en') if vision_delegacion else (),
        'mostrar_filtro_periodo': vision_delegacion,
        'mostrar_funcionario': vision_delegacion,
        'puede_eliminar_aprobadas': es_vision_global(request.user),
    })


@require_GET
def opciones_actividad(request):
    from gestion_institucional.models import Delegacion
    from vecinosApp.views import _datos_opcion_vecino, _filtro_busqueda_vecinos

    if not request.user.is_authenticated or not any(user_has_role_permission(request.user, f'actividades.{accion}') for accion in ('create', 'edit')):
        raise PermissionDenied
    territorio = request.GET.get('delegacion', '')
    if not territorio.isascii() or not territorio.isdigit() or len(territorio) > 18:
        return JsonResponse({})
    permitidas = Delegacion.objects.filter(activo=True)
    if not es_vision_global(request.user):
        propia = delegacion_activa_de(request) or delegacion_de(request.user)
        permitidas = permitidas.filter(pk=getattr(propia, 'pk', None))
    delegacion = get_object_or_404(permitidas, pk=territorio)
    consulta = request.GET.get('q', '').strip()
    if consulta:
        vecinos = Vecino.objects.filter(territorio=delegacion, estado=True).filter(
            _filtro_busqueda_vecinos(consulta, solo_identidad=True),
        ) if 2 <= len(consulta) <= 120 else Vecino.objects.none()
        respuesta = JsonResponse({'vecinos': [_datos_opcion_vecino(vecino) for vecino in vecinos.order_by('nombre')[:10]]})
        respuesta['Cache-Control'] = 'private, no-store'
        return respuesta
    funcionarios = Funcionario.objects.filter(delegacion=delegacion, cuenta__is_active=True).order_by('nombre')
    funcionario_id = request.GET.get('funcionario', '')
    elegido = funcionarios.filter(pk=funcionario_id).first() if funcionario_id.isascii() and funcionario_id.isdigit() and len(funcionario_id) <= 18 else None
    respuesta = JsonResponse({
        'funcionarios': list(funcionarios.values('id', 'nombre')),
        'items': list(ActividadForm.items_disponibles(elegido).values('id', 'nombre')),
        'compromisos': [
            {'id': c.pk, 'nombre': f'COMP-{c.pk} · {c.vecino}'}
            for c in Compromiso.objects.filter(territorio=delegacion, responsable_id=elegido.cuenta_id)
        ] if elegido else [],
    })
    respuesta['Cache-Control'] = 'private, no-store'
    return respuesta


@role_permission_required('actividades.create')
def crear_actividad(request):
    redireccion = redirigir_a_modal(request, 'actividades_app_lista', 'Registrar actividad')
    if redireccion:
        return redireccion
    compromiso_id = request.GET.get('compromiso') or request.POST.get('compromiso')
    usuario_actividad = request.user
    inicial = {}
    if compromiso_id:
        compromiso = Compromiso.objects.filter(pk=compromiso_id).select_related('territorio').first()
        if compromiso is not None:
            if es_vision_global(request.user) and compromiso.responsable_id:
                usuario_actividad = compromiso.responsable
            if compromiso.responsable_id == getattr(usuario_actividad, 'pk', None):
                inicial = {
                    'compromiso': compromiso,
                    'contacto': compromiso.vecino,
                    'telefono': compromiso.telefono,
                    'fecha': timezone.localdate(),
                }
    form = ActividadForm(
        request.POST or None, request.FILES or None,
        user=usuario_actividad, actor=request.user, delegacion_activa=delegacion_activa_de(request), initial=inicial,
    )
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            actividad = form.save()
            # El estado inicial siempre es Pendiente: la aprobación es exclusiva del verificador.
            if actividad.estado != Actividad.ESTADO_PENDIENTE:
                actividad.estado = Actividad.ESTADO_PENDIENTE
                actividad.save(update_fields=['estado'])
        messages.success(request, 'Actividad registrada correctamente.')
        if form.instance.compromiso_id:
            return guardado_ok(
                request,
                f"{reverse('tubo_tablero')}?compromiso={form.instance.compromiso_id}",
            )
        return guardado_ok(request, reverse('actividades_app_lista'))

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return respuesta_formulario(request, 'ActividadesApp/_modal_actividad.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Guardar actividad',
            'form_enctype': 'multipart/form-data',
        })
    return render(request, 'ActividadesApp/crear.html', {'form': form})


def _exigir_actividad_independiente(actividad):
    if hasattr(actividad, 'compromiso_revision_directa'):
        raise PermissionDenied('La revisión de esta actividad se gestiona desde su compromiso.')


@role_permission_required('actividades.edit')
def editar_actividad(request, actividad_id):
    actividad = get_object_or_404(actividades_visibles(request), pk=actividad_id)
    _exigir_actividad_independiente(actividad)
    redireccion = redirigir_a_modal(
        request, 'actividades_app_lista', f'Editar actividad ACT-{actividad.pk}',
    )
    if redireccion:
        return redireccion
    if actividad.estado in (Actividad.ESTADO_APROBADA, Actividad.ESTADO_CERRADA):
        messages.error(request, 'Una actividad aprobada o cerrada no se puede editar; solicita corrección al verificador.')
        return redirect('actividades_app_lista')

    form = ActividadForm(
        request.POST or None, request.FILES or None,
        instance=actividad, user=actividad.cuenta, actor=request.user, delegacion_activa=delegacion_activa_de(request),
    )
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            form.save()
        messages.success(request, 'Actividad actualizada correctamente.')
        return guardado_ok(request, reverse('actividades_app_lista'))

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return respuesta_formulario(request, 'ActividadesApp/_modal_actividad.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Guardar cambios',
            'form_enctype': 'multipart/form-data',
        })
    return render(request, 'ActividadesApp/crear.html', {'form': form, 'es_edicion': True})


@capability_required('valida_evidencias')
@role_permission_required('actividades.view')
def verificar_actividad(request, actividad_id):
    actividad = get_object_or_404(
        actividades_visibles(request).select_related('item__programacion'),
        pk=actividad_id,
    )
    _exigir_actividad_independiente(actividad)

    if request.method == 'POST':
        form = VerificacionActividadForm(request.POST)
        if form.is_valid():
            nuevo_estado = form.cleaned_data['estado']
            observacion = form.cleaned_data['observacion'].strip()
            with transaction.atomic():
                actividad = Actividad.objects.select_for_update().select_related(
                    'funcionario__delegacion', 'item__programacion', 'item__item_meta__periodo',
                ).get(pk=actividad.pk)
                _exigir_actividad_independiente(actividad)
                if actividad.item_id is not None and actividad.item.programacion_id:
                    from gestorPeriodosApp.models import ProgramacionPeriodo

                    ProgramacionPeriodo.objects.select_for_update().get(
                        pk=actividad.item.programacion_id,
                    )
                periodo_cerrado = actividad_en_periodo_cerrado(actividad)
                puede_verificar_periodo_cerrado = user_has_role_permission(
                    request.user, 'actividades.verify_closed_period',
                )
                if periodo_cerrado and not puede_verificar_periodo_cerrado:
                    mensaje = 'La actividad pertenece a un período cerrado y no es posible cambiar su estado.'
                    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                        form.add_error(None, mensaje)
                        return respuesta_formulario(request, 'partials/modal_form_body.html', {
                            'form': form,
                            'form_action': request.path,
                            'button_label': 'Guardar verificación',
                        })
                    messages.error(request, mensaje)
                    return redirect('dashboard_evidencias')
                if nuevo_estado == Actividad.ESTADO_APROBADA:
                    if actividad.item_id is None:
                        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                            form.add_error(None, 'La actividad aún no tiene un ítem asignado; no se puede aprobar.')
                            return respuesta_formulario(request, 'partials/modal_form_body.html', {
                                'form': form, 'form_action': request.path, 'button_label': 'Guardar verificación',
                            })
                        messages.error(request, 'La actividad aún no tiene un ítem asignado; no se puede aprobar.')
                        return redirect('dashboard_evidencias')
                    if not actividad.evidencias.exists():
                        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                            form.add_error(None, 'La actividad no tiene evidencias cargadas; no se puede aprobar.')
                            return respuesta_formulario(request, 'partials/modal_form_body.html', {
                                'form': form, 'form_action': request.path, 'button_label': 'Guardar verificación',
                            })
                        messages.error(request, 'La actividad no tiene evidencias cargadas; no se puede aprobar.')
                        return redirect('dashboard_evidencias')
                actividad.estado = nuevo_estado
                actividad.verificador = request.user
                actividad.verificado_en = timezone.now()
                actividad.observacion_verificacion = observacion
                campos = [
                    'estado', 'verificador', 'verificado_en', 'observacion_verificacion',
                ]

                if (
                    not periodo_cerrado
                    and nuevo_estado == Actividad.ESTADO_APROBADA
                    and not actividad.avance_aplicado
                ):
                    if actividad.item_id and actividad.funcionario_id:
                        ItemDesempeno = actividad.item.__class__
                        ItemDesempeno.objects.filter(pk=actividad.item_id).update(
                            avance=F('avance') + actividad.cantidad,
                        )
                        from ficha_desempeno.models import Funcionario
                        Funcionario.objects.filter(pk=actividad.funcionario_id).update(
                            avance_actual=F('avance_actual') + actividad.cantidad,
                        )
                    actividad.avance_aplicado = True
                    actividad.aplicado_en = timezone.now()
                    campos += ['avance_aplicado', 'aplicado_en']

                if (
                    not periodo_cerrado
                    and nuevo_estado in (Actividad.ESTADO_RECHAZADA, Actividad.ESTADO_CORRECCION)
                    and actividad.avance_aplicado
                ):
                    if actividad.item_id and actividad.funcionario_id:
                        ItemDesempeno = actividad.item.__class__
                        ItemDesempeno.objects.filter(pk=actividad.item_id).update(
                            avance=F('avance') - actividad.cantidad,
                        )
                        from ficha_desempeno.models import Funcionario
                        Funcionario.objects.filter(pk=actividad.funcionario_id).update(
                            avance_actual=F('avance_actual') - actividad.cantidad,
                        )
                    actividad.avance_aplicado = False
                    actividad.aplicado_en = None
                    campos += ['avance_aplicado', 'aplicado_en']

                actividad.save(update_fields=list(dict.fromkeys(campos)))
                VerificacionActividad.objects.create(
                    actividad=actividad,
                    estado=nuevo_estado,
                    verificador=request.user,
                    observacion=observacion,
                )
            messages.success(request, f'Actividad marcada como {nuevo_estado}.')
            return guardado_ok(request, reverse('dashboard_evidencias'))

        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return respuesta_formulario(request, 'partials/modal_form_body.html', {
                'form': form,
                'form_action': request.path,
                'button_label': 'Guardar verificación',
            })
    else:
        form = VerificacionActividadForm(initial={'estado': actividad.estado})

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Guardar verificación',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Verificar actividad ACT-{actividad.pk}',
        'description': 'Este cambio actualiza el avance del funcionario solo si la actividad se aprueba.',
        'button_label': 'Guardar verificación',
        'secondary_url': 'dashboard_evidencias',
        'secondary_label': 'Volver',
    })


@role_permission_required('actividades.edit')
@require_POST
def cerrar_actividad(request, actividad_id):
    """Cierra una actividad sin aplicar avance; se usa desde la agenda de compromisos."""
    actividad = get_object_or_404(actividades_visibles(request), pk=actividad_id)
    _exigir_actividad_independiente(actividad)
    es_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    if actividad.estado == Actividad.ESTADO_CERRADA:
        mensaje = f'La actividad ACT-{actividad.pk} ya estaba cerrada.'
        if es_ajax:
            return JsonResponse({'ok': True, 'mensaje': mensaje, 'estado': actividad.estado})
        messages.info(request, mensaje)
        return redirect(request.META.get('HTTP_REFERER') or reverse('actividades_app_lista'))

    observacion = (request.POST.get('observacion') or '').strip() or 'Actividad cerrada desdel Tubo.'
    with transaction.atomic():
        actividad.estado = Actividad.ESTADO_CERRADA
        actividad.verificador = request.user
        actividad.verificado_en = timezone.now()
        actividad.observacion_verificacion = observacion
        actividad.save(update_fields=[
            'estado', 'verificador', 'verificado_en', 'observacion_verificacion',
        ])
        VerificacionActividad.objects.create(
            actividad=actividad,
            estado=Actividad.ESTADO_CERRADA,
            verificador=request.user,
            observacion=observacion,
        )
    registrar_evento(
        'Actividad cerrada', request=request, identificador_objetivo=str(actividad.pk),
        valor_nuevo=Actividad.ESTADO_CERRADA,
    )
    mensaje = f'Actividad ACT-{actividad.pk} cerrada.'
    if es_ajax:
        return JsonResponse({'ok': True, 'mensaje': mensaje, 'estado': actividad.estado})
    messages.success(request, mensaje)
    return redirect(request.META.get('HTTP_REFERER') or reverse('actividades_app_lista'))


@role_permission_required('actividades.delete')
@require_POST
def eliminar_actividad(request, actividad_id):
    actividad = get_object_or_404(_actividades_visibles(request), pk=actividad_id)
    _exigir_actividad_independiente(actividad)
    if actividad.estado == Actividad.ESTADO_APROBADA and not es_vision_global(request.user):
        messages.error(request, 'Solo un administrador puede eliminar una actividad aprobada.')
        return redirect('actividades_app_lista')
    with transaction.atomic():
        if actividad.avance_aplicado:
            if actividad.item_id:
                ItemDesempeno = actividad.item.__class__
                ItemDesempeno.objects.filter(pk=actividad.item_id).update(
                    avance=F('avance') - actividad.cantidad,
                )
            if actividad.funcionario_id:
                from ficha_desempeno.models import Funcionario
                Funcionario.objects.filter(pk=actividad.funcionario_id).update(
                    avance_actual=F('avance_actual') - actividad.cantidad,
                )
            actividad.avance_aplicado = False
            actividad.aplicado_en = None
            actividad.save(update_fields=['avance_aplicado', 'aplicado_en'])
        referencia = actividad.pk
        actividad.delete(user=request.user)
    registrar_evento('Actividad eliminada (recuperable)', request=request, identificador_objetivo=str(referencia))
    messages.warning(request, f'La actividad ACT-{referencia} se movió a la papelera.')
    return eliminado_ok(request, reverse('actividades_app_lista'), f'La actividad ACT-{referencia} se movió a la papelera.')
