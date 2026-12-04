from smtplib import SMTPException

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.mail import BadHeaderError
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from auditoriaApp.services import registrar_evento
from rolCRUDApp.decorators import role_permission_required
from rolCRUDApp.permisos import roles_asignables
from loginApp.models import SecurityProfile
from loginApp.security import aplicar_filtro_delegacion, enviar_correo_credenciales
from sgr_project.exportar import exportar_excel
from sgr_project.crypto import huella_rut
from sgr_project.modal import eliminado_ok, es_peticion_ajax, guardado_ok, respuesta_formulario
from sgr_project.paginacion import paginar
from usuariosCRUDApp.forms import CuentaForm

User = get_user_model()


def _enmascarar_rut(rut):
    if not rut:
        return ''
    limpio = ''.join(ch for ch in rut if ch.isalnum())
    if len(limpio) <= 2:
        return '****'
    return f'{limpio[:2]}{"*" * (len(limpio) - 3)}{limpio[-1]}'


def _enmascarar_correo(correo):
    if not correo or '@' not in correo:
        return '****'
    local, dominio = correo.split('@', 1)
    return f'{local[:1]}***@{dominio}'


def _cuentas_filtradas(request, consulta):
    cuentas = aplicar_filtro_delegacion(
        request,
        User.objects.filter(is_superuser=False),
        'security_profile__delegacion',
    ).select_related('security_profile__delegacion').prefetch_related('asignaciones_roles__rol').order_by('username')
    if consulta:
        cuentas = cuentas.filter(
            Q(username__icontains=consulta)
            | Q(email__icontains=consulta)
            | Q(first_name__icontains=consulta)
            | Q(last_name__icontains=consulta)
            | Q(security_profile__codigo_funcionario__icontains=consulta)
            | Q(security_profile__rut_hash=huella_rut(consulta))
        )
    return cuentas


@role_permission_required('usuarios.view')
def cuentas_lista(request):
    consulta = request.GET.get('q', '').strip()
    page_obj, total = paginar(request, _cuentas_filtradas(request, consulta))
    cuentas = list(page_obj.object_list)
    for cuenta in cuentas:
        SecurityProfile.objects.get_or_create(user=cuenta)
    contexto = {
        'cuentas': cuentas,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
    }
    if es_peticion_ajax(request):
        return render(request, 'usuariosCRUDApp/_cuentas_tabla.html', contexto)
    return render(request, 'usuariosCRUDApp/cuentas_lista.html', contexto)


@role_permission_required('usuarios.view')
def exportar_cuentas(request):
    consulta = request.GET.get('q', '').strip()
    filas = []
    for cuenta in _cuentas_filtradas(request, consulta):
        roles = ', '.join(a.rol.nombre for a in cuenta.asignaciones_roles.filter(rol__estado=True))
        perfil = getattr(cuenta, 'security_profile', None)
        filas.append([
            cuenta.username,
            perfil.codigo_funcionario if perfil else '',
            _enmascarar_rut(perfil.rut) if perfil else '',
            cuenta.get_full_name(),
            _enmascarar_correo(cuenta.email),
            roles,
            'Activo' if cuenta.is_active else 'Inactivo',
        ])
    return exportar_excel(
        'cuentas-acceso.xlsx', 'Cuentas de acceso',
        ['Usuario', 'Código institucional', 'RUT', 'Nombre', 'Correo', 'Roles', 'Estado'],
        filas,
    )


def _enviar_credenciales(cuenta, password, request):
    try:
        return enviar_correo_credenciales(cuenta, password, request=request)
    except (OSError, SMTPException, BadHeaderError):
        registrar_evento('Fallo al enviar credenciales por correo', request=request, user=cuenta)
        return False


@role_permission_required('usuarios.create')
def crear_cuenta(request):
    form = CuentaForm(request.POST or None, actor=request.user)
    if request.method == 'POST' and form.is_valid():
        try:
            cuenta = form.save()
        except ValidationError as error:
            form.add_error('delegacion', error)
        else:
            from ficha_desempeno.models import Funcionario
            from catalogosApp.models import Cargo

            perfil = getattr(cuenta, 'security_profile', None)
            if (
                not cuenta.is_superuser
                and perfil is not None
                and perfil.delegacion_id
                and not Funcionario.objects.filter(cuenta=cuenta).exists()
            ):
                Funcionario.objects.create(
                    cuenta=cuenta,
                    nombre=cuenta.get_full_name() or cuenta.get_username(),
                    cargo='Funcionario',
                    cargo_ref=Cargo.objects.filter(nombre__iexact='Funcionario').first(),
                    delegacion=perfil.delegacion,
                )
            if _enviar_credenciales(cuenta, form.password_generada, request):
                messages.success(
                    request,
                    f'Cuenta creada con el usuario "{cuenta.username}". '
                    'Se envió la contraseña temporal al correo; al ingresar se pedirá un código de 6 dígitos '
                    'y el cambio obligatorio de contraseña.',
                )
            else:
                messages.warning(
                    request,
                    f'Cuenta creada con el usuario "{cuenta.username}". No se pudo enviar el correo; '
                    'pide al usuario que use "Recuperar contraseña" para definir una nueva.',
                )
            return guardado_ok(request, reverse('cuentas_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Crear cuenta',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': 'Crear cuenta de acceso',
        'description': 'Crea la cuenta de login y asigna sus roles y delegación. '
                       'El sistema generará una contraseña y la enviará por correo junto con un '
                       'enlace para cambiarla; la cuenta queda lista para ingresar.',
        'button_label': 'Crear cuenta',
        'secondary_url': 'cuentas_lista',
        'secondary_label': 'Volver a cuentas',
    })



def _puede_gestionar_cuenta(actor, cuenta):
    if actor.is_superuser:
        return True
    if cuenta.is_superuser:
        return False
    asignables = roles_asignables(actor)
    return not cuenta.asignaciones_roles.filter(rol__estado=True).exclude(rol__in=asignables).exists()


@role_permission_required('usuarios.edit')
def editar_cuenta(request, user_id):
    cuenta = get_object_or_404(
        aplicar_filtro_delegacion(
            request, User.objects.all(), 'security_profile__delegacion',
        ),
        pk=user_id,
    )
    if cuenta.pk == request.user.pk:
        messages.error(request, 'No puedes editar tu propia cuenta desde aquí. Usa tu perfil.')
        return redirect('cuentas_lista')
    if not _puede_gestionar_cuenta(request.user, cuenta):
        messages.error(request, 'No puedes editar una cuenta con privilegios fuera de tu alcance.')
        return redirect('cuentas_lista')
    form = CuentaForm(request.POST or None, user=cuenta, actor=request.user)
    if request.method == 'POST' and form.is_valid():
        try:
            form.save()
        except ValidationError as error:
            form.add_error('delegacion', error)
        else:
            messages.success(request, 'Cuenta actualizada correctamente.')
            return guardado_ok(request, reverse('cuentas_lista'))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar cambios',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Editar cuenta: {cuenta.get_username()}',
        'description': 'Actualiza los datos, el rol o la delegación de la cuenta. '
                       'La contraseña no se modifica desde aquí.',
        'button_label': 'Guardar cambios',
        'secondary_url': 'cuentas_lista',
        'secondary_label': 'Volver a cuentas',
    })


@role_permission_required('usuarios.delete')
@require_POST
def eliminar_cuenta(request, user_id):
    cuenta = get_object_or_404(
        aplicar_filtro_delegacion(
            request, User.objects.all(), 'security_profile__delegacion',
        ),
        pk=user_id,
    )
    if cuenta.pk == request.user.pk:
        messages.error(request, 'No puedes eliminar tu propia cuenta.')
        return redirect('cuentas_lista')
    if cuenta.is_superuser:
        messages.error(request, 'No se puede eliminar la cuenta de superusuario.')
        return redirect('cuentas_lista')
    if not _puede_gestionar_cuenta(request.user, cuenta):
        messages.error(request, 'No puedes eliminar una cuenta con privilegios fuera de tu alcance.')
        return redirect('cuentas_lista')
    nombre = cuenta.get_username()
    cuenta.delete()
    messages.success(request, f'Cuenta {nombre} eliminada correctamente.')
    return eliminado_ok(request, reverse('cuentas_lista'), f'Cuenta {nombre} eliminada correctamente.')
