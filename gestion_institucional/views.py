from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from rolCRUDApp.decorators import role_permission_required
from sgr_project.exportar import exportar_excel
from sgr_project.modal import eliminado_ok, es_peticion_ajax, guardado_ok, respuesta_formulario
from sgr_project.paginacion import paginar
from .forms import DelegacionForm
from .inicio import construir_contexto
from .models import Delegacion


def _delegaciones_filtradas(consulta):
    delegaciones = Delegacion.objects.select_related('delegado').all()
    if consulta:
        delegaciones = delegaciones.filter(
            Q(codigo__icontains=consulta)
            | Q(nombre__icontains=consulta)
            | Q(comuna__icontains=consulta)
            | Q(encargado__icontains=consulta)
            | Q(delegado__first_name__icontains=consulta)
            | Q(delegado__last_name__icontains=consulta)
            | Q(delegado__username__icontains=consulta)
            | Q(direccion__icontains=consulta)
            | Q(tipo__icontains=consulta)
        )
    return delegaciones



@login_required
def vista_inicio(request):
    return render(request, 'gestion_institucional/inicio.html', construir_contexto(request))


@role_permission_required('delegaciones.view')
def vista_delegaciones(request):
    consulta = request.GET.get('q', '').strip()
    page_obj, total = paginar(request, _delegaciones_filtradas(consulta))
    return render(request, 'gestion_institucional/delegaciones.html', {
        'delegaciones': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
    })


@role_permission_required('delegaciones.view')
def exportar_delegaciones(request):
    consulta = request.GET.get('q', '').strip()
    filas = [
        [d.codigo, d.nombre, d.comuna, d.tipo, d.direccion, d.nombre_delegado, 'Activa' if d.activo else 'Inactiva']
        for d in _delegaciones_filtradas(consulta)
    ]
    return exportar_excel(
        'delegaciones.xlsx', 'Delegaciones',
        ['Código', 'Nombre', 'Comuna', 'Tipo', 'Dirección', 'Encargado', 'Estado'],
        filas,
    )


@role_permission_required('delegaciones.create')
def crear_delegacion(request):
    form = DelegacionForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            form.save()
        except ValidationError as error:
            form.add_error('delegado', error)
        except IntegrityError:
            delegado = form.cleaned_data.get('delegado')
            if not delegado or not Delegacion.objects.filter(delegado=delegado).exclude(pk=form.instance.pk).exists():
                raise
            form.add_error('delegado', 'Este usuario ya está a cargo de otra delegación.')
        else:
            messages.success(request, 'Delegación creada correctamente.')
            return guardado_ok(request, reverse('delegaciones_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Crear delegación',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': 'Crear delegación',
        'description': 'Ingresa los datos de la nueva delegación.',
        'button_label': 'Crear delegación',
        'secondary_url': 'delegaciones_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('delegaciones.edit')
def editar_delegacion(request, delegacion_id):
    delegacion = get_object_or_404(Delegacion, pk=delegacion_id)
    form = DelegacionForm(request.POST or None, instance=delegacion)
    if request.method == 'POST' and form.is_valid():
        try:
            form.save()
        except ValidationError as error:
            form.add_error('delegado', error)
        except IntegrityError:
            delegado = form.cleaned_data.get('delegado')
            if not delegado or not Delegacion.objects.filter(delegado=delegado).exclude(pk=form.instance.pk).exists():
                raise
            form.add_error('delegado', 'Este usuario ya está a cargo de otra delegación.')
        else:
            messages.success(request, 'Delegación actualizada correctamente.')
            return guardado_ok(request, reverse('delegaciones_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Guardar cambios',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Editar delegación: {delegacion.nombre}',
        'description': 'Actualiza los datos de esta delegación.',
        'button_label': 'Guardar cambios',
        'secondary_url': 'delegaciones_lista',
        'secondary_label': 'Volver',
    })


@role_permission_required('delegaciones.delete')
@require_POST
def desactivar_delegacion(request, delegacion_id):
    delegacion = get_object_or_404(Delegacion, pk=delegacion_id)
    delegacion.activo = False
    delegacion.save(update_fields=['activo'])
    messages.success(request, f'Delegación "{delegacion.nombre}" desactivada correctamente.')
    return eliminado_ok(request, reverse('delegaciones_lista'), f'Delegación "{delegacion.nombre}" desactivada correctamente.')


@role_permission_required('delegaciones.edit')
@require_POST
def activar_delegacion(request, delegacion_id):
    delegacion = get_object_or_404(Delegacion, pk=delegacion_id)
    delegacion.activo = True
    delegacion.save(update_fields=['activo'])
    messages.success(request, f'Delegación "{delegacion.nombre}" reactivada correctamente.')
    return eliminado_ok(request, reverse('delegaciones_lista'), f'Delegación "{delegacion.nombre}" reactivada correctamente.')
