from django.db import transaction
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from auditoriaApp.services import registrar_evento
from rolCRUDApp.decorators import role_permission_required
from rolCRUDApp.forms import JerarquiaRolForm, RolForm, TipoRolForm
from rolCRUDApp.models import TipoRol, permiso, rol
from rolCRUDApp.permisos import (
    actor_tiene_rol, nivel_jerarquia_usuario, puede_cambiar_jerarquia, puede_gestionar_rol,
)
from sgr_project.exportar import exportar_excel
from sgr_project.modal import eliminado_ok, es_peticion_ajax, guardado_ok, respuesta_formulario
from sgr_project.paginacion import paginar

ACCIONES_ORDEN = ['view', 'create', 'edit', 'adjust', 'delete', 'manage']


MODULO_ETIQUETAS = {
    'movil': 'App móvil',
    'acceso': 'Alcance territorial',
    'delegaciones': 'Delegaciones',
    'desempeno': 'Desempeño',
    'agenda': 'Tubo',
    'social': 'Atención social',
    'evidencias': 'Evidencias',
    'metas': 'Metas',
    'auditoria': 'Auditoría',
    'resumen': 'Resumen alcalde',
    'usuarios': 'Usuarios',
    'roles': 'Roles',
    'catalogos': 'Catálogos',
    'atenciones': 'Ingreso de atención',
    'vecinos': 'Vecinos',
    'reportes': 'Reportes',
}

MODULO_ORDEN = [
    'delegaciones', 'desempeno', 'agenda', 'social', 'evidencias',
    'metas', 'auditoria', 'resumen', 'usuarios', 'roles',
    'catalogos', 'atenciones', 'vecinos', 'reportes',
]


def _orden_modulo(modulo):
    try:
        return MODULO_ORDEN.index(modulo)
    except ValueError:
        return len(MODULO_ORDEN)


def _agrupar_permisos(queryset):
    grupos = {}
    for item in queryset:
        grupos.setdefault(item.modulo, []).append(item)
    for lista in grupos.values():
        lista.sort(key=lambda x: ACCIONES_ORDEN.index(x.accion) if x.accion in ACCIONES_ORDEN else 99)
    ordenados = sorted(grupos.items(), key=lambda kv: _orden_modulo(kv[0]))
    return [
        {'modulo': modulo, 'etiqueta': MODULO_ETIQUETAS.get(modulo, modulo), 'items': items}
        for modulo, items in ordenados
    ]


def _permisos_agrupados(form):
    return _agrupar_permisos(form.fields['permisos'].queryset)


def _seleccionados(request, rol_actual=None):
    if request.method == 'POST':
        return {int(valor) for valor in request.POST.getlist('permisos') if valor.isdigit()}
    if rol_actual is not None:
        return set(rol_actual.asignaciones_permisos.filter(activo=True).values_list('permiso_id', flat=True))
    return set()


@role_permission_required('roles.view')
def inicio_rolCRUD(request):
    consulta = request.GET.get('q', '').strip()
    roles = rol.objects.prefetch_related('permisos').all()
    if consulta:
        roles = roles.filter(
            Q(nombre__icontains=consulta)
            | Q(descripcion__icontains=consulta)
            | Q(tipo_rol__icontains=consulta)
            | Q(ambito_acceso__icontains=consulta)
            | Q(permisos__nombre__icontains=consulta)
            | Q(permisos__codigo__icontains=consulta)
        ).distinct()
    page_obj, total = paginar(request, roles)
    return render(request, 'rolCRUDApp/rolCRUDApp.html', {
        'roles': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
    })


@role_permission_required('roles.view')
def exportar_roles(request):
    consulta = request.GET.get('q', '').strip()
    roles = rol.objects.prefetch_related('permisos').all()
    if consulta:
        roles = roles.filter(Q(nombre__icontains=consulta) | Q(descripcion__icontains=consulta))
    filas = [
        [r.nombre, r.descripcion, r.tipo_rol, r.ambito_acceso, r.permisos.count(),
         'Activo' if r.estado else 'Inactivo']
        for r in roles
    ]
    return exportar_excel(
        'roles.xlsx', 'Roles',
        ['Nombre', 'Descripción', 'Tipo', 'Ámbito', 'Permisos', 'Estado'],
        filas,
    )


@role_permission_required('roles.create')
@transaction.atomic
def crearrol(request):
    if request.method == 'POST':
        form = RolForm(request.POST, user=request.user)
        if form.is_valid():
            rol_guardado = form.save()
            registrar_evento('Creación de rol', request=request, identificador_objetivo=rol_guardado.nombre)
            messages.success(request, 'El rol fue creado correctamente.')
            return guardado_ok(request, reverse('inicio_rolCRUD'))
    else:
        form = RolForm(user=request.user)

    contexto = {
        'form': form,
        'modo_edicion': False,
        'titulo_formulario': 'Crear Rol',
        'permisos_agrupados': _permisos_agrupados(form),
        'seleccionados': _seleccionados(request),
    }
    if es_peticion_ajax(request):
        contexto['form_action'] = request.path
        return respuesta_formulario(request, 'rolCRUDApp/_rol_form.html', contexto)
    return render(request, 'rolCRUDApp/crearrol.html', contexto)


@role_permission_required('roles.edit')
@transaction.atomic
def editarrol(request, rol_id):
    roles = rol.objects.select_for_update() if request.method == 'POST' else rol.objects.all()
    rol_actual = get_object_or_404(roles, id=rol_id)
    if not puede_gestionar_rol(request.user, rol_actual):
        raise PermissionDenied('No puedes modificar un rol con más privilegios que el tuyo.')
    if actor_tiene_rol(request.user, rol_actual):
        raise PermissionDenied('No puedes modificar tu propio rol.')

    if request.method == 'POST':
        form = RolForm(request.POST, instance=rol_actual, user=request.user)
        if form.is_valid():
            form.save()
            registrar_evento('Edición de rol', request=request, identificador_objetivo=rol_actual.nombre)
            messages.success(request, 'El rol fue actualizado correctamente')
            return guardado_ok(request, reverse('inicio_rolCRUD'))
    else:
        form = RolForm(instance=rol_actual, user=request.user)

    contexto = {
        'form': form,
        'modo_edicion': True,
        'rol_actual': rol_actual,
        'titulo_formulario': 'Editar rol',
        'permisos_agrupados': _permisos_agrupados(form),
        'seleccionados': _seleccionados(request, rol_actual),
    }
    if es_peticion_ajax(request):
        contexto['form_action'] = request.path
        return respuesta_formulario(request, 'rolCRUDApp/_rol_form.html', contexto)
    return render(request, 'rolCRUDApp/crearrol.html', contexto)


@role_permission_required('usuarios.manage')
@transaction.atomic
def editar_jerarquia(request):
    actor = request.user
    roles = rol.objects.all()
    if request.method == 'POST':
        # Serializa cambios de jerarquía antes de evaluar el rango de ambos roles.
        list(roles.select_for_update().order_by('pk').values_list('pk', flat=True))
    nivel_actor = None if actor.is_superuser else nivel_jerarquia_usuario(actor)
    if not actor.is_superuser:
        elegibles = [
            objetivo.pk for objetivo in roles
            if puede_cambiar_jerarquia(actor, objetivo, nivel_actor)
        ]
        roles = rol.objects.filter(pk__in=elegibles)
    form = JerarquiaRolForm(
        request.POST if request.method == 'POST' else None, roles=roles, nivel_actor=nivel_actor,
    )
    if request.method == 'POST' and form.is_valid():
        objetivo = form.cleaned_data['rol_objetivo']
        nivel_anterior = objetivo.nivel_jerarquia
        objetivo.nivel_jerarquia = form.cleaned_data['nivel_jerarquia']
        objetivo.save(update_fields=['nivel_jerarquia'])
        registrar_evento(
            'Cambio de jerarquía de rol', request=request, identificador_objetivo=objetivo.nombre,
            valor_antiguo=str(nivel_anterior or 'Sin nivel'), valor_nuevo=str(objetivo.nivel_jerarquia),
        )
        messages.success(request, 'El nivel de jerarquía se guardó correctamente.')
        return redirect('editar_jerarquia')
    return render(request, 'rolCRUDApp/jerarquia.html', {
        'form': form, 'hay_roles': roles.exists(), 'nivel_actor': nivel_actor,
    })


@require_POST
@role_permission_required('roles.edit')
def cambiar_estado_rol(request, rol_id):
    rol_actual = get_object_or_404(rol, id=rol_id)
    if not puede_gestionar_rol(request.user, rol_actual):
        raise PermissionDenied('No puedes modificar un rol con más privilegios que el tuyo.')
    if actor_tiene_rol(request.user, rol_actual):
        raise PermissionDenied('No puedes modificar tu propio rol.')
    rol_actual.estado = not rol_actual.estado
    rol_actual.save(update_fields=['estado'])
    estado = 'habilitado' if rol_actual.estado else 'deshabilitado'
    registrar_evento(f'Rol {estado}', request=request, identificador_objetivo=rol_actual.nombre)
    messages.success(request, f'El rol fue {estado} correctamente.')
    return redirect('inicio_rolCRUD')


@require_POST
@role_permission_required('roles.delete')
def eliminarrol(request, rol_id):
    rol_actual = get_object_or_404(rol, id=rol_id)
    if not puede_gestionar_rol(request.user, rol_actual):
        raise PermissionDenied('No puedes eliminar un rol con más privilegios que el tuyo.')
    if actor_tiene_rol(request.user, rol_actual):
        raise PermissionDenied('No puedes eliminar tu propio rol.')
    nombre = rol_actual.nombre
    rol_actual.delete()
    registrar_evento('Eliminación de rol', request=request, identificador_objetivo=nombre)
    messages.success(request, f'El rol {nombre} fue eliminado correctamente.')
    return eliminado_ok(request, reverse('inicio_rolCRUD'), f'El rol {nombre} fue eliminado correctamente.')


@ensure_csrf_cookie
@role_permission_required('roles.view')
def permisos_lista(request):
    consulta = request.GET.get('q', '').strip()
    permisos_qs = permiso.objects.order_by('codigo')
    if consulta:
        permisos_qs = permisos_qs.filter(
            Q(nombre__icontains=consulta)
            | Q(codigo__icontains=consulta)
            | Q(descripcion__icontains=consulta)
        )
    page_obj, total = paginar(request, permisos_qs)
    grupos = _agrupar_permisos(page_obj.object_list)
    return render(request, 'rolCRUDApp/permisos_lista.html', {
        'grupos': grupos,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
    })


@role_permission_required('roles.view')
def tipos_rol_lista(request):
    consulta = request.GET.get('q', '').strip()
    tipos = TipoRol.objects.all()
    if consulta:
        tipos = tipos.filter(
            Q(nombre__icontains=consulta)
            | Q(codigo__icontains=consulta)
            | Q(descripcion__icontains=consulta)
        )
    page_obj, total = paginar(request, tipos)
    return render(request, 'rolCRUDApp/tipos_rol_lista.html', {
        'tipos': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
    })


@role_permission_required('roles.create')
def crear_tipo_rol(request):
    if request.method == 'POST':
        form = TipoRolForm(request.POST)
        if form.is_valid():
            tipo = form.save()
            registrar_evento('Creación de tipo de rol', request=request, identificador_objetivo=tipo.nombre)
            messages.success(request, 'El tipo de rol fue creado correctamente.')
            return guardado_ok(request, reverse('tipos_rol_lista'))
    else:
        form = TipoRolForm()

    contexto = {'form': form, 'modo_edicion': False, 'titulo_formulario': 'Crear tipo de rol'}
    if es_peticion_ajax(request):
        contexto['form_action'] = request.path
        return respuesta_formulario(request, 'rolCRUDApp/_tipo_rol_form.html', contexto)
    return render(request, 'rolCRUDApp/crear_tipo_rol.html', contexto)


@role_permission_required('roles.edit')
def editar_tipo_rol(request, tipo_id):
    tipo = get_object_or_404(TipoRol, pk=tipo_id)
    if request.method == 'POST':
        form = TipoRolForm(request.POST, instance=tipo)
        if form.is_valid():
            form.save()
            registrar_evento('Edición de tipo de rol', request=request, identificador_objetivo=tipo.nombre)
            messages.success(request, 'El tipo de rol fue actualizado correctamente.')
            return guardado_ok(request, reverse('tipos_rol_lista'))
    else:
        form = TipoRolForm(instance=tipo)

    contexto = {
        'form': form,
        'modo_edicion': True,
        'titulo_formulario': 'Editar tipo de rol',
        'tipo_actual': tipo,
    }
    if es_peticion_ajax(request):
        contexto['form_action'] = request.path
        return respuesta_formulario(request, 'rolCRUDApp/_tipo_rol_form.html', contexto)
    return render(request, 'rolCRUDApp/crear_tipo_rol.html', contexto)


@require_POST
@role_permission_required('roles.edit')
def cambiar_estado_tipo_rol(request, tipo_id):
    tipo = get_object_or_404(TipoRol, pk=tipo_id)
    tipo.activo = not tipo.activo
    tipo.save(update_fields=['activo'])
    estado = 'habilitado' if tipo.activo else 'deshabilitado'
    registrar_evento(f'Tipo de rol {estado}', request=request, identificador_objetivo=tipo.nombre)
    messages.success(request, f'El tipo de rol fue {estado} correctamente.')
    return redirect('tipos_rol_lista')


@require_POST
@role_permission_required('roles.delete')
def eliminar_tipo_rol(request, tipo_id):
    tipo = get_object_or_404(TipoRol, pk=tipo_id)
    if rol.objects.filter(tipo_rol=tipo.codigo).exists():
        messages.error(request, 'No se puede eliminar: hay roles que usan este tipo de rol.')
        return redirect('tipos_rol_lista')
    nombre = tipo.nombre
    tipo.delete()
    registrar_evento('Eliminación de tipo de rol', request=request, identificador_objetivo=nombre)
    messages.success(request, f'El tipo de rol {nombre} fue eliminado.')
    return eliminado_ok(request, reverse('tipos_rol_lista'), f'El tipo de rol {nombre} fue eliminado.')


@require_POST
@role_permission_required('roles.edit')
def toggle_permiso(request, permiso_id):
    if not request.user.is_superuser:
        raise PermissionDenied('Solo el superadministrador puede cambiar el catálogo de permisos.')
    permiso_obj = get_object_or_404(permiso, pk=permiso_id)
    permiso_obj.activo = not permiso_obj.activo
    permiso_obj.save(update_fields=['activo'])
    registrar_evento(
        'Permiso activado' if permiso_obj.activo else 'Permiso desactivado',
        request=request,
        identificador_objetivo=permiso_obj.codigo,
    )
    return JsonResponse({'activo': permiso_obj.activo})
