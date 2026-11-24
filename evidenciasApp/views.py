import os
import shutil
import uuid

from django.conf import settings
from django.contrib import messages
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from auditoriaApp.services import registrar_evento
from loginApp.security import aplicar_filtro_delegacion, delegacion_filtro
from ActividadesApp.views import actividades_visibles
from rolCRUDApp.decorators import (
    capability_required,
    role_permission_required,
    user_has_role_permission,
)
from sgr_project.modal import (
    eliminado_ok, es_peticion_ajax, guardado_ok, respuesta_formulario, url_fragmento,
)
from sgr_project.paginacion import paginar
from sgr_project.utils import nombre_de_usuario
from ActividadesApp.models import (
    Actividad,
    EvidenciaActividad,
    actividad_en_periodo_cerrado,
    periodo_de_actividad,
    programacion_de_actividad,
)
from .forms import EvidenciaEditForm, EvidenciaUploadForm
from .models import Evidencia


PLANTILLA_SUBIDA = 'evidenciasApp/_subir_form.html'


def _ruta_media(relativa):
    return os.path.join(settings.MEDIA_ROOT, *relativa.split('/'))


def mover_evidencia_a_carpeta(evidencia, nuevo_estado):
    """Mueve el archivo de la evidencia a la carpeta del nuevo estado.

    Solo aplica a archivos subidos a MEDIA (no a las rutas legacy de static/).
    """
    carpeta = Evidencia.CARPETA_POR_ESTADO.get(nuevo_estado)
    if not carpeta or not evidencia.imagen:
        return
    relativa = evidencia.imagen.replace('\\', '/')
    if relativa.startswith(('img/', '/static/', 'http://', 'https://')):
        return
    origen = _ruta_media(relativa)
    if not os.path.exists(origen):
        return
    destino_relativo = f'evidencias/{carpeta}/{os.path.basename(relativa)}'
    if os.path.abspath(origen) == os.path.abspath(_ruta_media(destino_relativo)):
        return
    destino = _ruta_media(destino_relativo)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    shutil.move(origen, destino)
    evidencia.imagen = destino_relativo


def _contexto_subida(request, form):
    return {
        'form': form,
        'responsable_nombre': nombre_de_usuario(request.user),
        'volver': request.POST.get('volver') or request.GET.get('volver') or '',
    }


def _compromiso_para_evidencia(request):
    """Compromiso precargado desde la agenda, respetando el alcance por delegación."""
    from agenda_colectiva.models import Compromiso

    compromiso_id = request.GET.get('compromiso') or request.POST.get('compromiso')
    if not compromiso_id:
        return None
    return aplicar_filtro_delegacion(
        request, Compromiso.objects.all(), 'territorio',
    ).filter(pk=compromiso_id).first()


def _puede_validar_evidencias(user):
    """True si la cuenta puede validar evidencias (capacidad o superusuario)."""
    if getattr(user, 'is_superuser', False):
        return True
    from rolCRUDApp.models import UserRole

    return UserRole.objects.filter(user=user, rol__estado=True, rol__valida_evidencias=True).exists()


def _delegacion_para_evidencia(request):
    """Delegación que se asigna sola a la evidencia: activa o la del perfil."""
    from loginApp.security import delegacion_activa_de

    return delegacion_filtro(request) or delegacion_activa_de(request)


def _imagen_previsualizacion(actividad):
    extensiones_imagen = {'jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'tiff'}
    for evidencia in actividad.evidencias.all():
        nombre = evidencia.archivo.name or ''
        extension = nombre.rsplit('.', 1)[-1].lower() if '.' in nombre else ''
        if extension in extensiones_imagen:
            return evidencia.archivo.url
    return static('img/evidenciasApp/image.png')


@role_permission_required('evidencias.view')
def dashboard_evidencias(request):
    consulta = request.GET.get('q', '').strip()
    actividades = actividades_visibles(request, prefetch_evidencias=False).prefetch_related(
        Prefetch('evidencias', queryset=EvidenciaActividad.objects.order_by('subido_en')),
    )
    if consulta:
        actividades = actividades.filter(
            Q(descripcion__icontains=consulta)
            | Q(codigo_evidencia__icontains=consulta)
            | Q(estado__icontains=consulta)
            | Q(funcionario__nombre__icontains=consulta)
            | Q(item__nombre__icontains=consulta)
            | Q(compromiso__vecino__icontains=consulta)
        )

    estados = [
        (Actividad.ESTADO_PENDIENTE, 'Pendientes', 'pendientes', 'secondary', 'bi-hourglass-split'),
        (Actividad.ESTADO_APROBADA, 'Aprobadas', 'aprobadas', 'success', 'bi-check-circle'),
        (Actividad.ESTADO_RECHAZADA, 'Rechazadas', 'rechazadas', 'danger', 'bi-x-circle'),
        (Actividad.ESTADO_CORRECCION, 'Correcciones solicitadas', 'correccion', 'warning', 'bi-exclamation-triangle'),
    ]
    puede_verificar_periodo_cerrado = user_has_role_permission(
        request.user, 'actividades.verify_closed_period',
    )
    conteos = {
        estado: actividades.filter(estado=estado).count()
        for estado, _, _, _, _ in estados
    }
    grupos = []
    for estado, etiqueta, clave, color, icono in estados:
        page_obj_grupo, total_grupo = paginar(
            request,
            actividades.filter(estado=estado),
            parametro=f'page_{clave}',
        )
        for actividad in page_obj_grupo.object_list:
            actividad.imagen_previsualizacion = _imagen_previsualizacion(actividad)
            actividad.periodo_cerrado = actividad_en_periodo_cerrado(actividad)
            actividad.mostrar_accion_verificar = (
                not actividad.periodo_cerrado or puede_verificar_periodo_cerrado
            )
            actividad.periodo_asociado = periodo_de_actividad(actividad)
            actividad.programacion_asociada = (
                programacion_de_actividad(actividad)
                or getattr(actividad.periodo_asociado, 'programacion', None)
            )
        grupos.append({
            'clave': clave,
            'titulo': etiqueta,
            'estado': estado,
            'color': color,
            'icono': icono,
            'total': conteos[estado],
            'page_obj': page_obj_grupo,
            'actividades': page_obj_grupo.object_list,
        })
    total = actividades.count()
    contexto = {
        'grupos': grupos,
        'total': total,
        'q': consulta,
        'pendientes_total': conteos[Actividad.ESTADO_PENDIENTE],
        'url_fragmento_evidencias': url_fragmento(request),
    }
    if request.GET.get('fragmento') == '1':
        return render(request, 'evidenciasApp/_dashboard_contenido.html', contexto)
    return render(request, 'evidenciasApp/dashboard.html', contexto)


@role_permission_required('evidencias.view')
def ver_evidencias_actividad(request, actividad_id):
    actividad = get_object_or_404(
        actividades_visibles(request, prefetch_evidencias=False).prefetch_related(
            Prefetch('evidencias', queryset=EvidenciaActividad.objects.order_by('subido_en')),
        ),
        pk=actividad_id,
    )
    evidencias = list(actividad.evidencias.all())
    extensiones_imagen = {'jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'tiff'}
    for evidencia in evidencias:
        nombre = evidencia.archivo.name or ''
        extension = nombre.rsplit('.', 1)[-1].lower() if '.' in nombre else ''
        evidencia.es_imagen = extension in extensiones_imagen
        evidencia.extension = extension.upper() or 'ARCHIVO'

    periodo_asociado = periodo_de_actividad(actividad)
    return render(request, 'evidenciasApp/ver_evidencias.html', {
        'actividad': actividad,
        'evidencias': evidencias,
        'periodo_asociado': periodo_asociado,
        'programacion_asociada': (
            programacion_de_actividad(actividad)
            or getattr(periodo_asociado, 'programacion', None)
        ),
    })


@role_permission_required('evidencias.create')
def subir_evidencia(request):
    delegacion = _delegacion_para_evidencia(request)
    volver = (request.POST.get('volver') or request.GET.get('volver') or '').strip()
    if request.method == 'POST':
        form = EvidenciaUploadForm(request.POST, request.FILES, delegacion=delegacion)
        if form.is_valid():
            imagen = form.cleaned_data['imagen']
            extension = os.path.splitext(imagen.name)[1].lower()
            nombre_archivo = f'evidencia_{int(timezone.now().timestamp())}_{uuid.uuid4().hex[:8]}{extension}'
            destino = os.path.join(settings.MEDIA_ROOT, 'evidencias', 'pendientes')
            os.makedirs(destino, exist_ok=True)
            ruta_completa = os.path.join(destino, nombre_archivo)
            with open(ruta_completa, 'wb+') as archivo_destino:
                for chunk in imagen.chunks():
                    archivo_destino.write(chunk)

            compromiso = form.cleaned_data['compromiso']
            if delegacion is None and compromiso is not None:
                delegacion = compromiso.territorio
            evidencia = Evidencia.objects.create(
                titulo=form.cleaned_data['titulo'],
                responsable=nombre_de_usuario(request.user),
                subido_por=request.user,
                delegacion=delegacion,
                origen=Evidencia.ORIGEN_ESCRITORIO,
                compromiso=compromiso,
                item_meta=form.cleaned_data.get('item_meta'),
                imagen=f'evidencias/pendientes/{nombre_archivo}',
                estado=Evidencia.ESTADO_PENDIENTE,
            )
            registrar_evento('Evidencia cargada', request=request, identificador_objetivo=str(evidencia.pk))
            messages.success(request, f'Evidencia "{evidencia.titulo}" cargada correctamente.')
            if volver == 'agenda':
                if es_peticion_ajax(request):
                    from django.http import JsonResponse
                    return JsonResponse({
                        'ok': True,
                        'recargar': True,
                        'mensaje': f'Evidencia "{evidencia.titulo}" cargada correctamente.',
                    })
                return redirect('tubo_tablero')
            if es_peticion_ajax(request):
                from django.http import JsonResponse
                return JsonResponse({'redirect': reverse('dashboard_evidencias')})
            return redirect('dashboard_evidencias')

        if es_peticion_ajax(request):
            return respuesta_formulario(request, PLANTILLA_SUBIDA, _contexto_subida(request, form))
        for errores in form.errors.values():
            for error in errores:
                messages.error(request, error)
        return redirect('dashboard_evidencias')

    inicial = {}
    compromiso_inicial = _compromiso_para_evidencia(request)
    if compromiso_inicial is not None:
        inicial['compromiso'] = compromiso_inicial.pk
        inicial['titulo'] = f'Evidencia COMP-{compromiso_inicial.pk} · {compromiso_inicial.vecino}'
    form = EvidenciaUploadForm(delegacion=delegacion, initial=inicial)
    if es_peticion_ajax(request):
        return respuesta_formulario(request, PLANTILLA_SUBIDA, _contexto_subida(request, form))
    return redirect('dashboard_evidencias')


@role_permission_required('evidencias.edit')
def editar_evidencia(request, evidencia_id):
    evidencia = get_object_or_404(
        aplicar_filtro_delegacion(request, Evidencia.objects.all(), 'delegacion'),
        pk=evidencia_id,
    )
    form = EvidenciaEditForm(request.POST or None, instance=evidencia)
    if request.method == 'POST' and form.is_valid():
        form.save()
        registrar_evento(
            'Evidencia actualizada', request=request,
            identificador_objetivo=str(evidencia.pk),
        )
        messages.success(request, 'Evidencia actualizada correctamente.')
        return guardado_ok(request, reverse('dashboard_evidencias'))

    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Guardar cambios',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Editar evidencia: {evidencia.titulo}',
        'description': 'Actualiza el título, el ítem de meta o el compromiso vinculado.',
        'button_label': 'Guardar cambios',
        'secondary_url': 'dashboard_evidencias',
        'secondary_label': 'Volver',
    })


@capability_required('valida_evidencias')
@role_permission_required('evidencias.edit')
@require_POST
def validar_evidencia(request, evidencia_id):
    evidencia = get_object_or_404(
        aplicar_filtro_delegacion(request, Evidencia.objects.all(), 'delegacion'),
        pk=evidencia_id,
    )
    nuevo = request.POST.get('estado')
    estado_anterior = evidencia.estado
    observacion = (request.POST.get('observacion') or '').strip()
    if nuevo == Evidencia.ESTADO_CORRECCION and len(observacion) < 15:
        messages.error(request, 'Para solicitar corrección debes indicar el motivo (mínimo 15 caracteres).')
        return redirect('dashboard_evidencias')
    if nuevo in dict(Evidencia.ESTADOS):
        evidencia.estado = nuevo
        evidencia.observacion = observacion
        evidencia.validado_por = request.user
        evidencia.validado_en = timezone.now()
        mover_evidencia_a_carpeta(evidencia, nuevo)
        evidencia.save(update_fields=['estado', 'imagen', 'observacion', 'validado_por', 'validado_en'])
        registrar_evento(
            f'Evidencia {nuevo}', request=request, identificador_objetivo=str(evidencia.pk),
            valor_antiguo=estado_anterior, valor_nuevo=nuevo,
        )
        messages.success(request, f'Evidencia "{evidencia.titulo}" marcada como {nuevo}.')
    return redirect('dashboard_evidencias')


@role_permission_required('evidencias.delete')
@require_POST
def eliminar_evidencia(request, evidencia_id):
    evidencia = get_object_or_404(
        aplicar_filtro_delegacion(request, Evidencia.objects.all(), 'delegacion'),
        pk=evidencia_id,
    )
    titulo = evidencia.titulo
    evidencia.delete(user=request.user)
    registrar_evento('Evidencia eliminada (recuperable)', request=request, identificador_objetivo=str(evidencia_id))
    messages.success(request, f'Evidencia "{titulo}" movida a la papelera y recuperable.')
    return eliminado_ok(request, reverse('dashboard_evidencias'), f'Evidencia "{titulo}" movida a la papelera.')
