import re

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from auditoriaApp.services import registrar_evento
from gestion_institucional.models import Delegacion
from sgr_project.busqueda import filtro_rut, prefijo_rut
from loginApp.security import filtrar_alcance_listado
from loginApp.security import (
    aplicar_filtro_delegacion, delegacion_activa_de, delegacion_de, es_vision_global,
)
from rolCRUDApp.decorators import role_permission_required, user_has_role_permission
from sgr_project.modal import (
    eliminado_ok, es_peticion_ajax, guardado_ok, redirigir_a_modal, respuesta_formulario,
)
from sgr_project.paginacion import paginar
from .forms import JuntaVecinalForm, VecinoForm, puede_seleccionar_delegacion
from .models import JuntaVecinal, Vecino, VecinoRutPrefijo


def _vecinos_visibles(request):
    queryset = Vecino.objects.select_related('territorio', 'junta_vecinal').all()
    return aplicar_filtro_delegacion(request, queryset, 'territorio')


def _filtro_busqueda_vecinos(consulta, solo_identidad=False):
    """Nombre, territorio, junta, RUT completo y RUT parcial (índice de prefijos)."""
    filtro = Q(nombre__icontains=consulta) | filtro_rut(consulta, 'rut_hash')
    if not solo_identidad:
        filtro |= Q(territorio__nombre__icontains=consulta) | Q(junta_vecinal__nombre__icontains=consulta)
    parcial = prefijo_rut(consulta)
    if parcial:
        longitud, huella = parcial
        filtro |= Q(pk__in=VecinoRutPrefijo.objects.filter(
            longitud=longitud, huella=huella,
        ).values('vecino_id'))
    return filtro


def _rut_visible(rut):
    limpio = re.sub(r'[^0-9Kk]', '', rut or '').upper()
    if len(limpio) <= 3:
        return limpio
    return f'{limpio[:2]}.***.***-{limpio[-1]}'


def _datos_opcion_vecino(vecino, incluir_telefono=True):
    try:
        rut = vecino.rut
    except Exception:
        rut = ''
    datos = {
        'value': vecino.pk,
        'nombre': vecino.nombre,
        'label': f'{vecino.nombre} · {rut}' if rut else vecino.nombre,
        'rut': _rut_visible(rut),
        'territorio': vecino.territorio_id,
    }
    if incluir_telefono:
        datos['telefono'] = vecino.telefono
    return datos


@role_permission_required('vecinos.view')
def vecinos_lista(request):
    consulta = request.GET.get('q', '').strip()
    vecinos = filtrar_alcance_listado(request, _vecinos_visibles(request), 'territorio')
    if consulta:
        vecinos = vecinos.filter(_filtro_busqueda_vecinos(consulta))
    page_obj, total = paginar(request, vecinos)
    return render(request, 'vecinosApp/vecinos_lista.html', {
        'vecinos': page_obj.object_list,
        'paginacion_en_contenido': True,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
    })


@role_permission_required('vecinos.view')
@require_GET
@never_cache
def buscar_vecinos(request):
    """Autocompletado de vecinos por nombre o RUT parcial, acotado a la delegación."""
    consulta = (request.GET.get('q') or '').strip()
    if len(consulta) < 2:
        return JsonResponse({'results': []})
    vecinos = _vecinos_visibles(request).filter(estado=True).filter(
        _filtro_busqueda_vecinos(consulta),
    )
    territorio_id = (request.GET.get('territorio') or '').strip()
    if territorio_id.isdigit():
        vecinos = vecinos.filter(territorio_id=territorio_id)
    return JsonResponse({'results': [
        {
            'id': vecino.pk,
            'nombre': vecino.nombre,
            'rut': _rut_visible(vecino.rut),
            'telefono': vecino.telefono,
            'territorio': vecino.territorio.nombre,
            'territorio_id': vecino.territorio_id,
        }
        for vecino in vecinos.order_by('nombre')[:10]
    ]})


@role_permission_required('vecinos.create')
def crear_vecino_rapido(request):
    """Alta mínima desde otros formularios (por ejemplo, juntas vecinales)."""
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'mensaje': 'Método no permitido.'}, status=405)
    datos = request.POST.copy()
    permitir_delegacion = puede_seleccionar_delegacion(request.user)
    delegacion = None
    if not permitir_delegacion:
        delegacion = delegacion_principal_vecinos(request)
        if delegacion is None:
            return JsonResponse({'ok': False, 'mensaje': 'Tu cuenta no tiene una delegación activa.'}, status=400)
        if not datos.get('territorio'):
            datos['territorio'] = delegacion.pk
    form = VecinoForm(
        datos, delegacion_fija=delegacion, permitir_delegacion=permitir_delegacion,
    )
    if not form.is_valid():
        errores = {campo: list(mensajes) for campo, mensajes in form.errors.items()}
        if permitir_delegacion and not datos.get('territorio'):
            errores['territorio'] = ['Selecciona la delegación de la junta antes de guardar al vecino.']
        mensajes = ' '.join(mensaje for lista in errores.values() for mensaje in lista)
        return JsonResponse({'ok': False, 'mensaje': mensajes, 'errores': errores}, status=400)
    vecino = form.save()
    registrar_evento('Vecino creado', request=request, identificador_objetivo=vecino.rut)
    return JsonResponse({
        'ok': True,
        'vecino': _datos_opcion_vecino(vecino),
        'mensaje': f'Vecino {vecino.nombre} creado y seleccionado.',
    })



def delegacion_principal_vecinos(request):
    delegacion = delegacion_de(request.user)
    return delegacion if delegacion and delegacion.activo else None


def _form_vecino(request, data=None, instance=None):
    permitir_delegacion = puede_seleccionar_delegacion(request.user)
    inicial = None
    fija = None
    if permitir_delegacion:
        if instance is None:
            delegacion = delegacion_activa_de(request) or delegacion_de(request.user)
            if delegacion:
                inicial = {'territorio': delegacion.pk}
    else:
        fija = instance.territorio if instance else delegacion_principal_vecinos(request)
    return VecinoForm(
        data, instance=instance, initial=inicial, delegacion_fija=fija,
        permitir_delegacion=permitir_delegacion,
    )


@role_permission_required('vecinos.create')
def crear_vecino(request):
    redireccion = redirigir_a_modal(request, 'vecinos_lista', 'Nuevo vecino')
    if redireccion:
        return redireccion
    form = _form_vecino(request, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        vecino = form.save()
        registrar_evento('Vecino creado', request=request, identificador_objetivo=vecino.rut)
        if es_peticion_ajax(request):
            return JsonResponse({
                'ok': True,
                'accion': 'insertar',
                'target': '#vecinos-tabla tbody',
                'html': render_to_string(
                    'vecinosApp/_fila_vecino.html', {'vecino': vecino}, request=request,
                ),
                'vecino': _datos_opcion_vecino(vecino),
                'mensaje': 'Vecino creado correctamente.',
            })
        messages.success(request, 'Vecino creado correctamente.')
        return guardado_ok(request, reverse('vecinos_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Guardar vecino',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': 'Nuevo vecino',
        'description': 'Registra los datos del vecino y su territorio.',
        'button_label': 'Guardar vecino',
        'secondary_url': 'vecinos_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('vecinos.edit')
def editar_vecino(request, vecino_id):
    vecino = get_object_or_404(_vecinos_visibles(request), pk=vecino_id)
    redireccion = redirigir_a_modal(request, 'vecinos_lista', f'Editar vecino: {vecino.nombre}')
    if redireccion:
        return redireccion
    form = _form_vecino(request, request.POST or None, instance=vecino)
    if request.method == 'POST' and form.is_valid():
        vecino = form.save()
        registrar_evento('Vecino editado', request=request, identificador_objetivo=vecino.rut)
        if es_peticion_ajax(request):
            return JsonResponse({
                'ok': True,
                'accion': 'reemplazar',
                'selector': f'[data-row="vecino-{vecino.pk}"]',
                'html': render_to_string(
                    'vecinosApp/_fila_vecino.html', {'vecino': vecino}, request=request,
                ),
                'vecino': _datos_opcion_vecino(vecino),
                'mensaje': 'Vecino actualizado correctamente.',
            })
        messages.success(request, 'Vecino actualizado correctamente.')
        return guardado_ok(request, reverse('vecinos_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Guardar cambios',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Editar vecino: {vecino.nombre}',
        'description': 'Actualiza los datos del vecino.',
        'button_label': 'Guardar cambios',
        'secondary_url': 'vecinos_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('vecinos.delete')
@require_POST
def eliminar_vecino(request, vecino_id):
    vecino = get_object_or_404(_vecinos_visibles(request), pk=vecino_id)
    nombre = vecino.nombre
    vecino.delete(user=request.user)
    registrar_evento('Vecino eliminado (recuperable)', request=request, identificador_objetivo=nombre)
    messages.success(request, f'Vecino "{nombre}" movido a la papelera y recuperable.')
    return eliminado_ok(request, reverse('vecinos_lista'), f'Vecino "{nombre}" movido a la papelera.')


# --- CRUD de juntas vecinales ---

def _juntas_visibles(request):
    queryset = JuntaVecinal.objects.select_related(
        'territorio', 'presidente_vecino', 'secretario', 'tesorero',
    ).all()
    return aplicar_filtro_delegacion(request, queryset, 'territorio')


def _territorios_juntas_permitidos(request):
    activos = Delegacion.objects.filter(activo=True)
    if es_vision_global(request.user):
        return activos
    territorio = delegacion_activa_de(request) or delegacion_de(request.user)
    return activos.filter(pk=territorio.pk) if territorio is not None else activos.none()


@login_required
@require_GET
@never_cache
def sugerir_vecinos_directiva(request):
    if not any(user_has_role_permission(request.user, permiso)
               for permiso in ('juntas.create', 'juntas.edit')):
        raise PermissionDenied
    consulta = request.GET.get('q', '').strip()
    territorio = request.GET.get('territorio', '')
    if not re.fullmatch(r'[0-9]{1,19}', territorio) or not 2 <= len(consulta) <= 150:
        return JsonResponse({'results': []})
    if not _territorios_juntas_permitidos(request).filter(pk=territorio).exists():
        return JsonResponse({'results': []})
    vecinos = Vecino.objects.filter(territorio_id=territorio, estado=True).filter(
        _filtro_busqueda_vecinos(consulta, solo_identidad=True),
    ).order_by('nombre', 'pk')[:10]
    return JsonResponse({'results': [
        {'id': vecino.pk, 'nombre': vecino.nombre, 'rut': _rut_visible(vecino.rut)}
        for vecino in vecinos
    ]})


def _guardar_junta_con_vecinos(form):
    campos_cargos = ('presidente_vecino', 'secretario', 'tesorero')
    seleccionados = {
        form.cleaned_data[campo].pk: form.cleaned_data[campo]
        for campo in campos_cargos
        if form.cleaned_data.get(campo) is not None
    }

    with transaction.atomic():
        if form.instance.pk:
            JuntaVecinal.objects.select_for_update().get(pk=form.instance.pk)
        vecinos_bloqueados = {
            vecino.pk: vecino
            for vecino in Vecino.objects.select_for_update().filter(pk__in=seleccionados)
        }
        territorio = form.cleaned_data['territorio']
        for campo in campos_cargos:
            seleccionado = form.cleaned_data.get(campo)
            if seleccionado is None:
                continue
            vecino = vecinos_bloqueados.get(seleccionado.pk)
            if vecino is None:
                form.add_error(campo, 'El vecino seleccionado ya no está disponible.')
                continue
            asignado_actual = getattr(form.instance, f'{campo}_id') == vecino.pk
            if not vecino.estado and not asignado_actual:
                form.add_error(campo, 'Solo se pueden seleccionar vecinos activos.')
            if vecino.territorio_id != territorio.pk:
                form.add_error(campo, 'El vecino debe pertenecer a la delegación de la junta.')
        if form.errors:
            return None

        return form.save()


@role_permission_required('juntas.view')
def juntas_lista(request):
    consulta = request.GET.get('q', '').strip()
    juntas = filtrar_alcance_listado(request, _juntas_visibles(request), 'territorio').order_by('territorio__nombre', 'nombre')
    if consulta:
        juntas = juntas.filter(
            Q(nombre__icontains=consulta)
            | Q(numero_personalidad_juridica__icontains=consulta)
            | Q(numero_registro_directorio__icontains=consulta)
            | Q(territorio__nombre__icontains=consulta)
            | Q(presidente__icontains=consulta)
            | Q(presidente_vecino__nombre__icontains=consulta)
            | Q(secretario__nombre__icontains=consulta)
            | Q(tesorero__nombre__icontains=consulta)
        )
    page_obj, total = paginar(request, juntas)
    return render(request, 'vecinosApp/juntas_lista.html', {
        'juntas': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
    })


@role_permission_required('juntas.create')
def crear_junta(request):
    activa = delegacion_activa_de(request) if es_vision_global(request.user) else None
    form = JuntaVecinalForm(
        request.POST or None, territorios_permitidos=_territorios_juntas_permitidos(request),
        initial={'territorio': activa.pk} if activa else None,
    )
    if request.method == 'POST' and form.is_valid():
        junta = _guardar_junta_con_vecinos(form)
        if junta is not None:
            registrar_evento('Junta vecinal creada', request=request, identificador_objetivo=junta.nombre)
            messages.success(request, 'Junta vecinal creada correctamente.')
            return guardado_ok(request, reverse('juntas_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Guardar junta',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': 'Nueva junta vecinal',
        'description': 'Registra la organización vecinal y su territorio.',
        'button_label': 'Guardar junta',
        'secondary_url': 'juntas_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('juntas.edit')
def editar_junta(request, junta_id):
    junta = get_object_or_404(_juntas_visibles(request), pk=junta_id)
    form = JuntaVecinalForm(
        request.POST or None, instance=junta,
        territorios_permitidos=_territorios_juntas_permitidos(request),
    )
    if request.method == 'POST' and form.is_valid():
        junta_guardada = _guardar_junta_con_vecinos(form)
        if junta_guardada is not None:
            registrar_evento('Junta vecinal editada', request=request, identificador_objetivo=junta.nombre)
            messages.success(request, 'Junta vecinal actualizada correctamente.')
            return guardado_ok(request, reverse('juntas_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Guardar cambios',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Editar junta: {junta.nombre}',
        'description': 'Actualiza los datos de la junta vecinal.',
        'button_label': 'Guardar cambios',
        'secondary_url': 'juntas_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('juntas.delete')
@require_POST
def eliminar_junta(request, junta_id):
    junta = get_object_or_404(_juntas_visibles(request), pk=junta_id)
    nombre = junta.nombre
    junta.delete(user=request.user)
    registrar_evento('Junta vecinal eliminada (recuperable)', request=request, identificador_objetivo=nombre)
    messages.success(request, f'Junta vecinal "{nombre}" movida a la papelera y recuperable.')
    return eliminado_ok(request, reverse('juntas_lista'), f'Junta vecinal "{nombre}" movida a la papelera.')
