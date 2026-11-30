import os
import shutil
import uuid

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F, Prefetch, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from auditoriaApp.services import registrar_evento
from agenda_colectiva.models import Compromiso, CompromisoAvance
from agenda_colectiva.services import (ajustar_puntaje_compromiso, compromisos_para_adjuntar,
                                       puede_consultar_adjuntos, puede_gestionar_adjuntos_en_peticion, tiene_evidencia_anterior, validar_envio_compromiso)
from gestorPeriodosApp.models import ProgramacionPeriodo
from loginApp.security import filtrar_alcance_listado
from loginApp.security import aplicar_filtro_delegacion, delegacion_filtro
from ActividadesApp.views import actividades_visibles
from rolCRUDApp.decorators import (
    capability_required,
    role_permission_required,
    user_has_capability,
    user_has_role_permission,
)
from sgr_project.versioning import version_coincide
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
from .forms import EvidenciaEditForm, EvidenciaUploadForm, validar_adjunto_compromiso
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
    compromiso_id = request.GET.get('compromiso') or request.POST.get('compromiso')
    if not compromiso_id:
        return None
    if not compromiso_id.isascii() or not compromiso_id.isdigit() or len(compromiso_id) > 18:
        return None
    return compromisos_para_adjuntar(request).filter(pk=compromiso_id).first()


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
    ).filter(compromiso_revision_directa__isnull=True)
    actividades = filtrar_alcance_listado(request, actividades, 'delegacion')
    if consulta:
        actividades = actividades.filter(
            Q(descripcion__icontains=consulta)
            | Q(delegacion__nombre__icontains=consulta)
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
    compromisos = aplicar_filtro_delegacion(
        request, Compromiso.objects.filter(estado=Compromiso.ESTADO_REALIZADO),
        'territorio',
    ).select_related('territorio', 'responsable', 'item', 'programacion').prefetch_related('actividades_app').order_by('-pk')
    compromisos = filtrar_alcance_listado(request, compromisos, 'territorio')
    if consulta:
        filtro_compromisos = Q(descripcion__icontains=consulta) | Q(vecino__icontains=consulta) | Q(territorio__nombre__icontains=consulta)
        codigo = consulta.upper().removeprefix('COMP-')
        if codigo.isascii() and codigo.isdigit() and len(codigo) <= 18:
            filtro_compromisos |= Q(pk=int(codigo))
        compromisos = compromisos.filter(filtro_compromisos)
    estilos = {grupo['clave']: (grupo['color'], grupo['icono']) for grupo in grupos}
    grupos_compromisos = []
    for clave, titulo, filtro in (
        ('pendientes', 'Pendientes', Q(revision=Compromiso.REVISION_PENDIENTE)),
        ('aceptados', 'Aprobadas', Q(revision=Compromiso.REVISION_ACEPTADA)),
        ('rechazados', 'Rechazadas', Q(revision=Compromiso.REVISION_RECHAZADA)),
        ('correccion', 'Correcciones solicitadas', Q(revision=Compromiso.REVISION_CORRECCION)),
    ):
        filas = compromisos.filter(filtro, revision_por_actividad=False)
        pagina, cantidad = paginar(request, filas, parametro=f'page_compromisos_{clave}')
        color, icono = estilos[{'aceptados': 'aprobadas', 'rechazados': 'rechazadas'}.get(clave, clave)]
        grupos_compromisos.append({'titulo': titulo, 'clave': clave, 'pagina': pagina, 'total': cantidad,
                                    'color': color, 'icono': icono})

    total = actividades.count()
    contexto = {
        'grupos': grupos,
        'total': total,
        'q': consulta,
        'pendientes_total': conteos[Actividad.ESTADO_PENDIENTE]
        + grupos_compromisos[0]['total'],
        'grupos_compromisos': grupos_compromisos,
        'puede_revisar_compromisos': (
            user_has_capability(request.user, 'valida_evidencias')
            and user_has_role_permission(request.user, 'evidencias.edit')
        ),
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


def _guardar_archivo_evidencia(imagen):
    extension = os.path.splitext(imagen.name)[1].lower()
    nombre_archivo = f'evidencia_{int(timezone.now().timestamp())}_{uuid.uuid4().hex[:8]}{extension}'
    relativa = f'evidencias/pendientes/{nombre_archivo}'
    destino = _ruta_media(relativa)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, 'wb') as archivo:
        for bloque in imagen.chunks():
            archivo.write(bloque)
    return relativa


def _compromisos_evidencias(request):
    return aplicar_filtro_delegacion(request, Compromiso.objects.all(), 'territorio')


@login_required
@require_http_methods(("GET", "POST"))
def evidencias_compromiso(request, compromiso_id):
    solo_lectura = request.GET.get('solo_lectura') == '1'
    puede_ver = user_has_role_permission(request.user, 'evidencias.view')
    tiene_agenda = user_has_role_permission(request.user, 'agenda.view')
    if solo_lectura and request.method != 'GET':
        raise PermissionDenied

    with transaction.atomic():
        consulta = Compromiso.objects.all()
        if request.method == 'POST':
            consulta = consulta.select_for_update()
        compromiso = get_object_or_404(consulta, pk=compromiso_id)
        puede_subir = not solo_lectura and puede_gestionar_adjuntos_en_peticion(request, compromiso)
        puede_eliminar = puede_subir
        consulta_agenda = puede_consultar_adjuntos(request, compromiso)
        consulta_bandeja = not tiene_agenda and puede_ver and _compromisos_evidencias(request).filter(
            pk=compromiso.pk,
        ).exists()
        if not (puede_subir or consulta_agenda or consulta_bandeja):
            raise PermissionDenied
        eliminada = False
        errores = []
        guardadas = 0
        if request.method == 'POST' and 'eliminar' in request.POST:
            if not puede_eliminar:
                raise PermissionDenied
            folio = request.POST['eliminar']
            if not folio.isascii() or not folio.isdigit() or len(folio) > 18:
                from django.http import Http404

                raise Http404
            evidencia = get_object_or_404(compromiso.evidencias, pk=folio)
            if (compromiso.estado == Compromiso.ESTADO_REALIZADO
                    and compromiso.evidencias.count() == 1 and not tiene_evidencia_anterior(compromiso)):
                errores.append('Un compromiso realizado debe conservar al menos una evidencia.')
            else:
                evidencia.delete(user=request.user)
                registrar_evento('Evidencia eliminada (recuperable)', request=request, identificador_objetivo=str(evidencia.pk))
                eliminada = True
        elif request.method == 'POST':
            if not puede_subir:
                raise PermissionDenied
            archivos = request.FILES.getlist('imagen')
            if not 1 <= len(archivos) <= 10:
                errores.append('Selecciona entre uno y diez archivos por tanda.')
            else:
                for archivo in archivos:
                    try:
                        validar_adjunto_compromiso(archivo)
                    except ValidationError as exc:
                        errores.append(f'{archivo.name}: {exc.messages[0]}')
                        continue
                    evidencia = Evidencia.objects.create(
                        titulo=f'COMP-{compromiso.pk}', compromiso=compromiso,
                        delegacion=compromiso.territorio, responsable=nombre_de_usuario(request.user),
                        subido_por=request.user, imagen=_guardar_archivo_evidencia(archivo),
                    )
                    registrar_evento('Evidencia cargada', request=request, identificador_objetivo=str(evidencia.pk))
                    guardadas += 1
        if eliminada or guardadas:
            Compromiso.objects.filter(pk=compromiso.pk).update(version=F('version') + 1)
        visibles = Actividad.objects.all() if consulta_agenda or puede_subir else actividades_visibles(
            request, prefetch_evidencias=False,
        )
        actividades = list(visibles.filter(compromiso=compromiso, evidencias__isnull=False)
                           .distinct().prefetch_related('evidencias'))
        total_directas = compromiso.evidencias.count()
        protege_ultima = (compromiso.estado == Compromiso.ESTADO_REALIZADO
                          and total_directas == 1 and not tiene_evidencia_anterior(compromiso))
        return render(request, 'evidenciasApp/_compromiso_evidencias.html', {
            'actividades_con_adjuntos': actividades,
            'compromiso': compromiso, 'puede_subir': puede_subir, 'errores': errores, 'guardadas': guardadas,
            'puede_eliminar': puede_eliminar and not protege_ultima, 'eliminada': eliminada,
            'protege_ultima': puede_eliminar and protege_ultima, 'total_directas': total_directas,
            'total_actividades': sum(actividad.evidencias.count() for actividad in compromiso.actividades_app.all()),
        }, status=400 if errores else 200)


@capability_required('valida_evidencias')
@role_permission_required('evidencias.edit')
@require_http_methods(('GET', 'POST'))
@transaction.atomic
def verificar_compromiso(request, compromiso_id):
    from django import forms

    visible = get_object_or_404(_compromisos_evidencias(request), pk=compromiso_id)
    programacion = None
    if visible.programacion_id:
        programacion = ProgramacionPeriodo.objects.select_for_update().get(pk=visible.programacion_id)
    compromiso = get_object_or_404(_compromisos_evidencias(request).select_for_update(), pk=compromiso_id)
    if (
        compromiso.estado != Compromiso.ESTADO_REALIZADO
        or compromiso.es_historico
        or compromiso.revision_por_actividad
    ):
        raise PermissionDenied

    class RevisionForm(forms.Form):
        version = forms.IntegerField(required=False, widget=forms.HiddenInput)
        estado = forms.ChoiceField(label='Decisión', choices=Compromiso.DECISIONES_REVISION,
                                   widget=forms.Select(attrs={'class': 'form-select'}))
        comentario = forms.CharField(label='Comentario', required=False, max_length=2000,
                                     widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 4}))

    form = RevisionForm(request.POST if request.method == 'POST' else None, initial={'version': compromiso.version})
    if request.method == 'GET' and compromiso.item_id is None:
        form.fields['estado'].choices = [
            opcion for opcion in Compromiso.DECISIONES_REVISION if opcion[0] != Compromiso.REVISION_ACEPTADA
        ]
        form.fields['estado'].help_text = 'Para aceptar el compromiso, primero hay que asignarle un ítem vigente.'
    if request.method == 'POST' and form.is_valid():
        estado = form.cleaned_data['estado']
        comentario = form.cleaned_data['comentario']
        hoy = timezone.localdate()
        if not version_coincide(compromiso, form.cleaned_data['version']):
            form.add_error(None, 'El compromiso o sus evidencias cambiaron. Vuelve a abrir la revisión.')
        elif (
            programacion is None or compromiso.programacion_id != programacion.pk
            or programacion.estado != ProgramacionPeriodo.ESTADO_ACTIVO
            or programacion.inicio_real is None
            or not programacion.inicio_real <= hoy <= programacion.fecha_fin
        ):
            form.add_error(None, 'El compromiso debe pertenecer a un período activo para revisarlo.')
        elif estado != Compromiso.REVISION_ACEPTADA and len(comentario) < 15:
            form.add_error('comentario', 'Indica el motivo de la decisión (mínimo 15 caracteres).')
        if not form.errors and estado == Compromiso.REVISION_ACEPTADA:
            try:
                validar_envio_compromiso(compromiso)
            except ValidationError as exc:
                form.add_error(None, exc)
        if not form.errors:
            avance_anterior = bool(compromiso.actividad_revision_anterior_id and
                                    compromiso.actividad_revision_anterior.avance_aplicado)
            aplicar_avance = estado == Compromiso.REVISION_ACEPTADA and not avance_anterior
            ajustar_puntaje_compromiso(compromiso, int(aplicar_avance) - int(compromiso.avance_por_revision_directa))
            Compromiso.objects.filter(pk=compromiso.pk).update(
                revision=estado, comentario_revision=comentario, verificador=request.user,
                avance_revision_convertida=bool(compromiso.actividad_revision_anterior_id and aplicar_avance),
                verificado_en=timezone.now(), version=F('version') + 1,
            )
            CompromisoAvance.objects.create(
                compromiso=compromiso, estado=compromiso.estado, usuario=request.user,
                observacion=f'Revisión: {estado}. {comentario}'.strip(),
            )
            registrar_evento(
                'Compromiso verificado', request=request, identificador_objetivo=str(compromiso.pk),
                valor_antiguo=compromiso.revision, valor_nuevo=estado,
            )
            if es_peticion_ajax(request):
                return JsonResponse({'ok': True, 'recargar': True, 'mensaje': 'Revisión guardada.'})
            return redirect('dashboard_evidencias')
    return respuesta_formulario(request, 'partials/modal_form_body.html', {
        'form': form, 'form_action': request.path, 'button_label': 'Guardar verificación',
    })


@role_permission_required('evidencias.create')
@transaction.atomic
def subir_evidencia(request):
    delegacion = _delegacion_para_evidencia(request)
    volver = (request.POST.get('volver') or request.GET.get('volver') or '').strip()
    if request.method == 'POST':
        form = EvidenciaUploadForm(request.POST, request.FILES, delegacion=delegacion)
        form.fields['compromiso'].queryset = compromisos_para_adjuntar(request)
        if form.is_valid():
            imagen = form.cleaned_data['imagen']
            compromiso = form.cleaned_data['compromiso']
            if compromiso is not None:
                compromiso = get_object_or_404(Compromiso.objects.select_for_update(), pk=compromiso.pk)
                if not puede_gestionar_adjuntos_en_peticion(request, compromiso):
                    raise PermissionDenied
                delegacion = compromiso.territorio
            evidencia = Evidencia.objects.create(
                titulo=f'COMP-{compromiso.pk}' if compromiso else form.cleaned_data['titulo'],
                responsable=nombre_de_usuario(request.user),
                subido_por=request.user,
                delegacion=delegacion,
                origen=Evidencia.ORIGEN_ESCRITORIO,
                compromiso=compromiso,
                item_meta=None if compromiso else form.cleaned_data.get('item_meta'),
                imagen=_guardar_archivo_evidencia(imagen),
                estado=Evidencia.ESTADO_PENDIENTE,
            )
            if compromiso:
                Compromiso.objects.filter(pk=compromiso.pk).update(version=F('version') + 1)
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
    form.fields['compromiso'].queryset = compromisos_para_adjuntar(request)
    if es_peticion_ajax(request):
        return respuesta_formulario(request, PLANTILLA_SUBIDA, _contexto_subida(request, form))
    return redirect('dashboard_evidencias')


@role_permission_required('evidencias.edit')
def editar_evidencia(request, evidencia_id):
    evidencia = get_object_or_404(
        aplicar_filtro_delegacion(request, Evidencia.objects.all(), 'delegacion'),
        pk=evidencia_id,
    )
    if evidencia.compromiso_id:
        raise PermissionDenied
    form = EvidenciaEditForm(request.POST or None, instance=evidencia)
    form.fields['compromiso'].queryset = Compromiso.objects.none()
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
    if evidencia.compromiso_id and not evidencia.compromiso.revision_por_actividad:
        raise PermissionDenied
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
    if evidencia.compromiso_id:
        raise PermissionDenied
    titulo = evidencia.titulo
    evidencia.delete(user=request.user)
    registrar_evento('Evidencia eliminada (recuperable)', request=request, identificador_objetivo=str(evidencia_id))
    messages.success(request, f'Evidencia "{titulo}" movida a la papelera y recuperable.')
    return eliminado_ok(request, reverse('dashboard_evidencias'), f'Evidencia "{titulo}" movida a la papelera.')
