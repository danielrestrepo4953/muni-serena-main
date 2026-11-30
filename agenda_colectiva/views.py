import calendar
import re
from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import F
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from auditoriaApp.services import registrar_evento
from atencion_social.models import AtencionCaso, CasoSocial
from atencion_social.services import puede_editar_etapa
from ActividadesApp.models import Actividad as ActividadApp
from loginApp.security import filtrar_alcance_listado
from loginApp.security import (
    aplicar_filtro_delegacion,
    delegacion_activa_de,
    delegacion_filtro,
    es_vision_global,
    obtener_perfil,
)
from rolCRUDApp.decorators import capability_required, role_permission_required, user_has_role_permission
from sgr_project.modal import (
    eliminado_ok, es_peticion_ajax, respuesta_formulario,
)
from sgr_project.paginacion import paginar
from .forms import CompromisoForm, etiqueta_gestion
from .models import ComentarioCompromiso, Compromiso, CompromisoAvance
from .services import (ajustar_puntaje_compromiso, alcance_adjuntos, delegaciones_gestion_compromiso,
                       filtrar_revision_vigente,
                       items_compromiso, limitar_compromisos_por_delegacion, puede_gestionar_adjuntos, puede_gestionar_compromiso,
                       programaciones_vigentes_compromisos, validar_envio_compromiso)
from django.views.decorators.http import require_GET, require_http_methods, require_POST

User = get_user_model()

POR_COLUMNA = 10
DIAS_PROXIMO_VENCIMIENTO = 7


def _compromisos_visibles(request):
    """Delegado: solo los compromisos de su delegación activa. Alcalde/admin: todos."""
    queryset = Compromiso.objects.select_related(
        'responsable', 'territorio', 'area_apoyo', 'caso_social', 'unidad', 'item', 'programacion', 'vecino_padron', 'actividad_origen', 'etapa_social',
    ).prefetch_related('avances__usuario', 'evidencias', 'actividades_app__evidencias')
    return limitar_compromisos_por_delegacion(request, queryset)


def _compromisos_del_tablero(request):
    return filtrar_revision_vigente(_compromisos_visibles(request))


@role_permission_required('agenda.view')
@require_http_methods(('GET', 'POST'))
@transaction.atomic
def comentarios_compromiso(request, compromiso_id):
    visibles = _compromisos_del_tablero(request).filter(pk=compromiso_id)
    queryset = Compromiso.objects.filter(pk__in=visibles.values('pk'))
    if request.method == 'POST':
        queryset = queryset.select_for_update()
    compromiso = get_object_or_404(queryset)
    global_ = user_has_role_permission(request.user, 'agenda.manage_all')
    territorios = delegaciones_gestion_compromiso(request)
    activa = delegacion_activa_de(request)
    if activa:
        territorios.add(activa.pk)
    local = compromiso.territorio_id in territorios
    escribir = not compromiso.es_historico and (global_ or local)
    moderar = escribir and (
        global_ or user_has_role_permission(request.user, 'agenda.manage_delegation')
    )
    error = ''
    contenido = ''
    if request.method == 'POST':
        accion = request.POST.get('accion')
        if accion == 'eliminar':
            comentario_id = request.POST.get('comentario', '')
            if not re.fullmatch(r'[0-9]{1,18}', comentario_id):
                raise Http404
            comentario = get_object_or_404(compromiso.comentarios, pk=int(comentario_id))
            if compromiso.es_historico or not (moderar or comentario.autor_id == request.user.pk):
                raise PermissionDenied
            comentario.delete(user=request.user)
            registrar_evento('Comentario de compromiso retirado', request=request,
                             identificador_objetivo=str(compromiso.pk))
        elif accion == 'agregar':
            if not escribir:
                raise PermissionDenied
            contenido = request.POST.get('contenido', '').strip()
            if not 1 <= len(contenido) <= 2000:
                error = 'Escribe un comentario de entre 1 y 2000 caracteres.'
            else:
                compromiso.comentarios.create(autor=request.user, contenido=contenido)
                registrar_evento('Comentario de compromiso agregado', request=request,
                                 identificador_objetivo=str(compromiso.pk))
                contenido = ''
        else:
            error = 'Selecciona una acción válida.'
    return respuesta_formulario(request, 'agenda_colectiva/_comentarios_compromiso.html', {
        'compromiso': compromiso,
        'comentarios': compromiso.comentarios.select_related('autor'),
        'escribir': escribir,
        'moderar': moderar,
        'contenido': contenido,
        'error': error,
    }, ok=not error)


def _consulta_folio(consulta):
    """Clasifica la consulta: código COMP-#, número suelto o texto libre."""
    texto = (consulta or '').strip().lower()
    if texto.startswith(('comp', '#')):
        digitos = re.sub(r'[^0-9]', '', texto)
        return 'codigo', (digitos or None)
    if texto.isdigit():
        return 'numero', texto
    return 'texto', None


def _texto_seguro(compromiso, atributo):
    """Lee un campo sin romper la búsqueda si un dato cifrado está corrupto."""
    try:
        return getattr(compromiso, atributo) or ''
    except Exception:
        return ''


def _coincide_busqueda(compromiso, objetivo):
    """Búsqueda tolerante en los campos visibles del compromiso."""
    campos = (
        _texto_seguro(compromiso, 'vecino'),
        _texto_seguro(compromiso, 'descripcion'),
        _texto_seguro(compromiso, 'telefono'),
        _texto_seguro(compromiso, 'codigo_verificacion_foto'),
        compromiso.territorio.nombre if compromiso.territorio_id else '',
        _texto_seguro(compromiso, 'nombre_responsable'),
        _texto_seguro(compromiso, 'estado'),
        _texto_seguro(compromiso, 'mes_com'),
        compromiso.area_apoyo.nombre if compromiso.area_apoyo_id else '',
        compromiso.unidad.nombre if compromiso.unidad_id else '',
        f'COMP-{compromiso.pk}',
    )
    return any(objetivo in str(valor).lower() for valor in campos)


def _normalizar_nombre(valor):
    import unicodedata

    texto = unicodedata.normalize('NFKD', str(valor or '')).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', texto).strip().lower()


def _asociar_vecino_registrado(compromisos):
    """Agrega el RUT del vecino registrado que coincide por nombre y territorio."""
    if not compromisos:
        return
    from vecinosApp.models import Vecino

    territorios = {c.territorio_id for c in compromisos if c.territorio_id}
    vecinos = Vecino.objects.filter(territorio_id__in=territorios).values(
        'pk', 'nombre', 'rut', 'territorio_id',
    )
    indice = {}
    for vecino in vecinos:
        clave = (_normalizar_nombre(vecino['nombre']), vecino['territorio_id'])
        indice[clave] = vecino if clave not in indice else None
    for compromiso in compromisos:
        caso = compromiso.caso_social
        vinculado = compromiso.vecino_padron
        vecino = indice.get((_normalizar_nombre(compromiso.vecino), compromiso.territorio_id))
        compromiso.vecino_rut = (
            _texto_seguro(caso, 'rut_vecino') if caso else
            _texto_seguro(vinculado, 'rut') if vinculado else (vecino['rut'] if vecino else '')
        )
        compromiso.vecino_asociado_id = (
            caso.vecino_id if caso else vinculado.pk if vinculado else (vecino['pk'] if vecino else None)
        )


def _es_proximo(compromiso, hoy, limite):
    return (
        compromiso.estado != Compromiso.ESTADO_REALIZADO
        and hoy <= compromiso.fecha_compromiso <= limite
    )


def _es_vencido(compromiso, hoy):
    return (
        compromiso.estado != Compromiso.ESTADO_REALIZADO
        and compromiso.fecha_compromiso < hoy
    )


def _usuarios_reasignables(request, delegacion, vision_global):
    """Usuarios a los que se puede reasignar un compromiso según el alcance."""
    if vision_global:
        return User.objects.filter(is_active=True).order_by('first_name', 'last_name')
    if delegacion is not None:
        return User.objects.filter(
            is_active=True,
            security_profile__delegacion=delegacion,
        ).order_by('first_name', 'last_name')
    return User.objects.none()


def _origen_social(request, parametros):
    etapa_id = parametros.get('etapa')
    caso_id = parametros.get('caso')
    if not etapa_id and not caso_id:
        return None, None
    if not all(user_has_role_permission(request.user, permiso) for permiso in ('social.view', 'agenda.create')):
        raise PermissionDenied
    identificador = etapa_id or caso_id
    if not identificador.isascii() or not identificador.isdecimal() or len(identificador) > 18:
        raise Http404

    casos = aplicar_filtro_delegacion(request, CasoSocial.objects.filter(delegacion__isnull=False), 'delegacion')
    if etapa_id:
        etapa = get_object_or_404(AtencionCaso.objects.filter(caso__in=casos), pk=etapa_id)
        caso = get_object_or_404(casos, pk=etapa.caso_id)
        if not puede_editar_etapa(request.user, etapa):
            raise PermissionDenied
        return caso, etapa
    return get_object_or_404(casos, pk=caso_id), None


def _form_compromiso_social(request, caso, etapa=None, datos=None):
    delegacion = delegacion_activa_de(request)
    inicial = {'territorio': delegacion.pk if delegacion else None}
    if caso:
        gestion = etapa or caso.atenciones.order_by('-etapa').first()
        descripcion = ''
        if gestion:
            descripcion = f'[Atención social] {gestion.servicio}'
            if gestion.observacion:
                descripcion += f'. {gestion.observacion}'
        inicial = {
            'caso_social': caso,
            'etapa_social': etapa,
            'vecino_registrado': caso.vecino_id,
            'vecino': caso.nombre_vecino,
            'telefono': caso.telefono,
            'territorio': caso.delegacion,
            'descripcion': descripcion[:200],
            'fecha_compromiso': timezone.localdate() + timedelta(days=3),
            'responsable': request.user,
        }
        if datos is not None:
            datos = datos.copy()
            datos['territorio'] = str(caso.delegacion_id)
    global_ = es_vision_global(request.user) or user_has_role_permission(request.user, 'agenda.manage_all')
    delegacion_fija = caso.delegacion if caso else None if global_ else delegacion_filtro(request)
    return CompromisoForm(
        datos, initial=inicial, delegacion_fija=delegacion_fija,
        restringir=not global_, user=request.user, origen_social=caso,
    )


def _contexto_tubo(request, form=None, caso_origen=None, etapa_origen=None):
    consulta = request.GET.get('q', '').strip()
    vision_global = es_vision_global(request.user) or user_has_role_permission(request.user, 'agenda.manage_all')
    alcance_global = vision_global
    if vision_global and request.session.get('alcance_listados') == 'delegacion':
        vision_global = False
        delegacion = delegacion_activa_de(request)
    else:
        delegacion = None if vision_global else delegacion_filtro(request)
    compromisos = list(filtrar_alcance_listado(request, _compromisos_del_tablero(request), 'territorio'))
    alcance_evidencias = alcance_adjuntos(request.user)
    for compromiso in compromisos:
        compromiso.puede_gestionar = puede_gestionar_compromiso(request, compromiso)
        compromiso.puede_adjuntar = puede_gestionar_adjuntos(request.user, compromiso, alcance=alcance_evidencias)
        compromiso.total_evidencias_actividad = (
            sum(
                len(actividad.evidencias.all())
                for actividad in compromiso.actividades_app.all()
            )
            + len(compromiso.evidencias.all())
        )
    _asociar_vecino_registrado(compromisos)
    if consulta:
        originales = compromisos
        objetivo = consulta.lower()
        tipo, numero = _consulta_folio(objetivo)
        if tipo == 'codigo' and not numero:
            compromisos = []
        elif tipo != 'texto' and numero:
            exactos = [c for c in compromisos if str(c.pk) == numero]
            if tipo == 'codigo' or exactos:
                compromisos = exactos
            else:
                prefijo = []
                if len(numero) >= 2:
                    prefijo = [c for c in compromisos if str(c.pk).startswith(numero)]
                telefonos = []
                if not prefijo and len(numero) >= 4:
                    telefonos = [
                        c for c in compromisos
                        if numero in re.sub(r'\D', '', _texto_seguro(c, 'telefono'))
                    ]
                compromisos = prefijo or telefonos
        elif len(objetivo) < 2:
            compromisos = []
        else:
            compromisos = [c for c in compromisos if _coincide_busqueda(c, objetivo)]
        rut = re.sub(r'[.\s-]', '', consulta).upper()
        if tipo != 'codigo' and re.fullmatch(r'[0-9]{3,9}K?', rut):
            coincidencias = [
                c for c in originales if c.vecino_rut
                and re.sub(r'[^0-9K]', '', c.vecino_rut.upper()).startswith(rut)
            ]
            compromisos = list({c.pk: c for c in [*compromisos, *coincidencias]}.values())

    destacado = (request.GET.get('compromiso') or '').strip()
    compromiso_destacado_id = int(destacado) if destacado.isascii() and destacado.isdigit() and len(destacado) <= 18 else None

    hoy = timezone.localdate()
    limite = hoy + timedelta(days=DIAS_PROXIMO_VENCIMIENTO)
    vence = (request.GET.get('vence') or '').strip().lower()
    if vence == 'proximos':
        compromisos = [c for c in compromisos if _es_proximo(c, hoy, limite)]
    elif vence == 'vencidos':
        compromisos = [c for c in compromisos if _es_vencido(c, hoy)]
    else:
        vence = ''

    estados_solicitados = {
        estado.strip()
        for estado in request.GET.getlist('estado')
    }
    estados_filtro = [
        estado
        for estado, _ in Compromiso.ESTADOS
        if estado in estados_solicitados
    ]
    compromisos_para_avance = compromisos
    conteos_estado = {
        estado: sum(1 for compromiso in compromisos if compromiso.estado == estado)
        for estado, _ in Compromiso.ESTADOS
    }
    if estados_filtro:
        compromisos = [c for c in compromisos if c.estado in estados_filtro]

    if compromiso_destacado_id:
        compromisos = [c for c in compromisos if c.pk == compromiso_destacado_id]

    estado_por_columna = {
        'ingresado': Compromiso.ESTADO_INGRESADO,
        'pendiente': Compromiso.ESTADO_PENDIENTE,
        'en_proceso': Compromiso.ESTADO_EN_PROCESO,
        'realizado': Compromiso.ESTADO_REALIZADO,
    }
    columnas = {
        clave: [compromiso for compromiso in compromisos if compromiso.estado == estado]
        for clave, estado in estado_por_columna.items()
    }

    # Meta de cumplimiento colectiva del SGR (mínimo 80% exigido), sin el filtro de estado.
    totales = len(compromisos_para_avance)
    realizados = len([c for c in compromisos_para_avance if c.estado == Compromiso.ESTADO_REALIZADO])
    avance_comunal = (realizados / totales * 100) if totales else 100

    # Cada columna del Kanban se pagina por separado.
    kanban = {
        clave: Paginator(items, POR_COLUMNA).get_page(request.GET.get(f'page_{clave}'))
        for clave, items in columnas.items()
    }

    hoy = timezone.localdate()
    limite = hoy + timedelta(days=DIAS_PROXIMO_VENCIMIENTO)
    proximos_a_vencer = sorted(
        (c for c in compromisos if _es_proximo(c, hoy, limite)),
        key=lambda c: c.fecha_compromiso,
    )
    vencidos = sorted(
        (c for c in compromisos if _es_vencido(c, hoy)),
        key=lambda c: c.fecha_compromiso,
    )

    if form is None:
        form = _form_compromiso_social(request, caso_origen, etapa_origen)

    parametros_paginacion = request.GET.copy()
    for clave in ('fragmento', 'agenda_fragmento', 'caso', 'etapa'):
        parametros_paginacion.pop(clave, None)
    for clave in [clave for clave in parametros_paginacion if clave.startswith('page_')]:
        parametros_paginacion.pop(clave, None)

    parametros_base = parametros_paginacion.copy()
    parametros_base.pop('estado', None)
    url_todos_estados = parametros_base.copy()
    url_todos_estados['vista'] = 'kanban'
    filtros_estado = {}
    for clave, estado in estado_por_columna.items():
        seleccionados = list(estados_filtro)
        if estado in seleccionados:
            seleccionados.remove(estado)
        else:
            seleccionados.append(estado)
        parametros_toggle = parametros_base.copy()
        if seleccionados:
            parametros_toggle.setlist('estado', seleccionados)
        else:
            parametros_toggle.pop('estado', None)
        query_toggle = parametros_toggle.urlencode()
        filtros_estado[clave] = {
            'estado': estado,
            'seleccionado': estado in estados_filtro,
            'url': f'?{query_toggle}' if query_toggle else request.path,
        }

    url_sin_vence = parametros_base.copy()
    url_sin_vence.pop('vence', None)
    url_sin_compromiso = parametros_base.copy()
    url_sin_compromiso.pop('compromiso', None)

    return {
        'kanban': kanban,
        'compromisos': compromisos,
        'avance_comunal': round(avance_comunal, 2),
        'proximos_a_vencer': proximos_a_vencer,
        'vencidos': vencidos,
        'dias_proximo_vencimiento': DIAS_PROXIMO_VENCIMIENTO,
        'vence': vence,
        'vence_activo': bool(vence),
        'url_sin_vence': f'?{url_sin_vence.urlencode()}' if url_sin_vence else request.path,
        'compromiso_destacado_id': compromiso_destacado_id,
        'url_sin_compromiso': f'?{url_sin_compromiso.urlencode()}' if url_sin_compromiso else request.path,
        'caso_origen': caso_origen,
        'etapa_origen': etapa_origen,
        'form': form,
        'q': consulta,
        'estados_filtro': estados_filtro,
        'estados_filtro_activos': bool(estados_filtro),
        'conteos_estado': {
            'ingresado': conteos_estado[Compromiso.ESTADO_INGRESADO],
            'pendiente': conteos_estado[Compromiso.ESTADO_PENDIENTE],
            'en_proceso': conteos_estado[Compromiso.ESTADO_EN_PROCESO],
            'realizado': conteos_estado[Compromiso.ESTADO_REALIZADO],
        },
        'filtros_estado': filtros_estado,
        'filtro_query': parametros_paginacion.urlencode(),
        'url_todos_estados': f'?{url_todos_estados.urlencode()}',
        'delegacion_actual': delegacion,
        'vision_global': vision_global,
        'vista': request.GET.get('vista', 'kanban').strip().lower(),
        'usuarios_responsables': _usuarios_reasignables(request, delegacion, alcance_global),
    }


@role_permission_required('agenda.view')
def vista_tubo_tablero(request):
    caso, etapa = (None, None)
    if not any(request.GET.get(clave) == '1' for clave in ('fragmento', 'agenda_fragmento')):
        caso, etapa = _origen_social(request, request.GET)
    context = _contexto_tubo(request, caso_origen=caso, etapa_origen=etapa)
    parametros_live = request.GET.copy()
    for clave in ('agenda_fragmento', 'caso', 'etapa', 'abrir_modal', 'abrir_titulo'):
        parametros_live.pop(clave, None)
    parametros_live['fragmento'] = '1'
    context['url_fragmento_kanban'] = request.path + '?' + parametros_live.urlencode()
    if context['vista'] == 'tabla':
        context['page_obj'], context['total'] = paginar(request, context['compromisos'])
        context['compromisos'] = context['page_obj']
    if caso:
        context['modal_abierto'] = True
    if any(request.GET.get(clave) == '1' for clave in ('fragmento', 'agenda_fragmento')) and not es_peticion_ajax(request):
        parametros = request.GET.copy()
        for clave in ('fragmento', 'agenda_fragmento'):
            parametros.pop(clave, None)
        return redirect(request.path + ('?' + parametros.urlencode() if parametros else ''))
    if request.GET.get('agenda_fragmento') == '1':
        return render(request, 'agenda_colectiva/_agenda_resultados.html', context)
    if request.GET.get('fragmento') == '1':
        fragmento = '_tabla_resultados.html' if context['vista'] == 'tabla' else '_kanban_estado.html'
        return render(request, f'agenda_colectiva/{fragmento}', context)
    plantilla = 'agenda_colectiva/tubo_tabla.html' if context['vista'] == 'tabla' else 'agenda_colectiva/tubo_tablero.html'
    return render(request, plantilla, context)


@role_permission_required('agenda.view')
def vista_calendario_agenda(request):
    """Calendario mensual de compromisos de la agenda colectiva."""
    hoy = timezone.localdate()
    try:
        anio = int(request.GET.get('anio', hoy.year))
        mes = int(request.GET.get('mes', hoy.month))
    except (TypeError, ValueError):
        anio, mes = hoy.year, hoy.month
    if not (2000 <= anio <= 2100) or not (1 <= mes <= 12):
        anio, mes = hoy.year, hoy.month

    compromisos = list(
        _compromisos_del_tablero(request).filter(
            fecha_compromiso__year=anio,
            fecha_compromiso__month=mes,
        ).order_by('fecha_compromiso', 'pk')
    )
    por_dia = {}
    for compromiso in compromisos:
        por_dia.setdefault(compromiso.fecha_compromiso.day, []).append(compromiso)

    semanas = [
        [{'dia': dia, 'compromisos': por_dia.get(dia, [])} for dia in semana]
        for semana in calendar.Calendar(firstweekday=0).monthdayscalendar(anio, mes)
    ]

    primer_dia = date(anio, mes, 1)
    anterior = primer_dia - timedelta(days=1)
    siguiente = (primer_dia.replace(day=28) + timedelta(days=4)).replace(day=1)
    meses = [
        '', 'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
        'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre',
    ]
    return render(request, 'agenda_colectiva/calendario_agenda.html', {
        'semanas': semanas,
        'mes_nombre': meses[mes],
        'anio': anio,
        'mes': mes,
        'anterior': anterior,
        'siguiente': siguiente,
        'total': len(compromisos),
        'q': request.GET.get('q', ''),
    })


@role_permission_required('agenda.view')
def vista_actividades_compromiso(request, compromiso_id):
    """Actividades vinculadas a un compromiso, para el modal de la agenda."""
    compromiso = get_object_or_404(_compromisos_visibles(request), pk=compromiso_id)
    actividades = compromiso.actividades_app.select_related(
        'cuenta', 'funcionario',
    ).order_by('-fecha', '-pk')
    return render(request, 'agenda_colectiva/_actividades_compromiso.html', {
        'compromiso': compromiso,
        'actividades': actividades,
        'vision_global': es_vision_global(request.user),
    })


@role_permission_required('social.view')
@require_GET
def sugerir_casos_compromiso(request):
    from atencion_social.views import _casos_filtrados

    consulta = request.GET.get('q', '').strip()
    territorio = request.GET.get('territorio', '')
    if len(consulta) < 1 or not territorio.isascii() or not territorio.isdigit() or len(territorio) > 18:
        return JsonResponse({'resultados': []})
    if not (
        user_has_role_permission(request.user, 'agenda.create')
        or any(user_has_role_permission(request.user, f'agenda.manage_{alcance}')
               for alcance in ('own', 'delegation', 'all'))
    ):
        raise PermissionDenied
    casos = _casos_filtrados(request, consulta).filter(delegacion_id=territorio).select_related('delegacion', 'vecino').prefetch_related('atenciones')
    return JsonResponse({'resultados': [{
        'id': caso.pk, 'nombre': caso.nombre_vecino, 'telefono': caso.telefono,
        'vecino': caso.vecino_id, 'territorio': caso.delegacion_id,
        'gestiones': [{'id': gestion.pk, 'texto': etiqueta_gestion(gestion)}
                     for gestion in caso.atenciones.all()],
        'etiqueta': f'Caso #{caso.pk} · {caso.nombre_vecino} · {caso.creado_en:%d/%m/%Y} · {caso.delegacion.nombre}',
    } for caso in casos[:15]]})


@role_permission_required('agenda.create')
@transaction.atomic
def vista_crear_compromiso(request):
    if request.method != 'POST':
        return redirect('tubo_tablero')
    caso, etapa = _origen_social(request, request.POST)
    form = _form_compromiso_social(request, caso, etapa, datos=request.POST)
    if form.is_valid():
        compromiso = form.save(commit=False)
        compromiso.estado = Compromiso.ESTADO_INGRESADO
        compromiso.creado_por = request.user
        if compromiso.item_id:
            compromiso.programacion_id = compromiso.item.programacion_id
        compromiso.save()
        if es_peticion_ajax(request):
            return JsonResponse({'ok': True, 'mensaje': 'Compromiso creado correctamente.'})
        return redirect('tubo_tablero')

    context = _contexto_tubo(request, form=form, caso_origen=caso, etapa_origen=etapa)
    context['modal_abierto'] = True
    return render(request, 'agenda_colectiva/tubo_tablero.html', context)


@login_required
@transaction.atomic
def vista_editar_compromiso(request, compromiso_id):
    compromiso = get_object_or_404(
        Compromiso.objects.select_for_update().filter(pk__in=_compromisos_visibles(request).values('pk')),
        pk=compromiso_id,
    )
    if not puede_gestionar_compromiso(request, compromiso):
        raise PermissionDenied
    vision_global = es_vision_global(request.user) or user_has_role_permission(request.user, 'agenda.manage_all')
    delegacion = None if vision_global else compromiso.territorio
    if request.method == 'POST':
        anterior = Compromiso.objects.get(pk=compromiso.pk)
        territorio_anterior = anterior.territorio_id
        form = CompromisoForm(
            request.POST, instance=compromiso,
            delegacion_fija=delegacion, restringir=not vision_global, user=request.user,
        )
        if form.is_valid():
            compromiso = form.save(commit=False)
            cambia_atribucion = (
                compromiso.responsable_id, compromiso.item_id, compromiso.territorio_id
            ) != (anterior.responsable_id, anterior.item_id, anterior.territorio_id)
            if cambia_atribucion and anterior.revision_por_actividad:
                form.add_error('item', 'La atribución histórica se conserva en la actividad asociada.')
            elif cambia_atribucion and compromiso.estado == Compromiso.ESTADO_REALIZADO and not compromiso.item_id:
                form.add_error('item', 'Asigna un ítem vigente al nuevo responsable antes de guardar.')
            else:
                if compromiso.item_id:
                    compromiso.programacion_id = compromiso.item.programacion_id
                elif compromiso.territorio_id != territorio_anterior:
                    compromiso.programacion_id = programaciones_vigentes_compromisos().filter(
                        delegacion_id=compromiso.territorio_id,
                    ).values_list('pk', flat=True).first()
                if cambia_atribucion and anterior.revision in (Compromiso.REVISION_ACEPTADA, Compromiso.REVISION_RECHAZADA):
                    if anterior.avance_por_revision_directa:
                        ajustar_puntaje_compromiso(anterior, -1)
                    compromiso.avance_revision_convertida = False
                    compromiso.revision = Compromiso.REVISION_PENDIENTE
                    compromiso.verificado_en = None
                    compromiso.verificador_id = None
                compromiso.save()
                registrar_evento('Compromiso editado', request=request, identificador_objetivo=str(compromiso_id))
                if es_peticion_ajax(request):
                    return JsonResponse({'ok': True, 'recargar': True, 'mensaje': 'Compromiso actualizado correctamente.'})
                return redirect('tubo_tablero')
        if es_peticion_ajax(request):
            return respuesta_formulario(request, 'agenda_colectiva/_editar_compromiso_form.html', {
                'form': form, 'form_action': request.path, 'modal': True,
            })
        return render(request, 'agenda_colectiva/editar_compromiso.html', {
            'form': form, 'compromiso': compromiso, 'form_action': request.path,
        })

    form = CompromisoForm(
        instance=compromiso, delegacion_fija=delegacion, restringir=not vision_global, user=request.user,
    )
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'agenda_colectiva/_editar_compromiso_form.html', {
            'form': form, 'form_action': request.path, 'modal': True,
        })
    return render(request, 'agenda_colectiva/editar_compromiso.html', {
        'form': form, 'compromiso': compromiso, 'form_action': request.path,
    })


@login_required
@require_POST
@transaction.atomic
def reenviar_compromiso(request, compromiso_id):
    compromiso = get_object_or_404(Compromiso.objects.select_for_update().filter(
        pk__in=_compromisos_visibles(request).values('pk'),
    ), pk=compromiso_id)
    if not puede_gestionar_compromiso(request, compromiso) or compromiso.estado != Compromiso.ESTADO_REALIZADO or compromiso.revision != Compromiso.REVISION_CORRECCION:
        raise PermissionDenied
    try:
        validar_envio_compromiso(compromiso)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        Compromiso.objects.filter(pk=compromiso.pk).update(
            revision=Compromiso.REVISION_PENDIENTE, version=F('version') + 1,
        )
        registrar_evento('Compromiso reenviado a revisión', request=request, identificador_objetivo=str(compromiso.pk))
        messages.success(request, 'Compromiso reenviado a revisión.')
    return redirect('tubo_tablero')


@role_permission_required('agenda.delete')
@require_POST
@transaction.atomic
def vista_eliminar_compromiso(request, compromiso_id):
    compromiso = get_object_or_404(Compromiso.objects.select_for_update().filter(
        pk__in=_compromisos_visibles(request).values('pk'),
    ), pk=compromiso_id)
    if not puede_gestionar_compromiso(request, compromiso) or not compromiso.editable or compromiso.estado == Compromiso.ESTADO_REALIZADO:
        raise PermissionDenied
    compromiso.delete(user=request.user)
    registrar_evento('Compromiso eliminado (recuperable)', request=request, identificador_objetivo=str(compromiso_id))
    messages.warning(request, f'El compromiso {compromiso_id} se movió a la papelera y puede restaurarse.')
    return eliminado_ok(request, reverse('tubo_tablero'), f'El compromiso {compromiso_id} se movió a la papelera.')


@login_required
def vista_cambiar_estado(request, compromiso_id):
    if request.method != 'POST':
        return redirect('tubo_tablero')

    es_ajax = es_peticion_ajax(request)
    nuevo_estado = request.POST.get('estado')
    observacion = (request.POST.get('observacion') or '').strip()
    error = None

    try:
        with transaction.atomic():
            compromiso = Compromiso.objects.select_for_update().filter(
                pk__in=_compromisos_visibles(request).values('pk'), pk=compromiso_id,
            ).first()
            if compromiso is None:
                error = 'Compromiso no encontrado.'
            elif nuevo_estado not in dict(Compromiso.ESTADOS):
                error = 'Estado no válido.'
            elif nuevo_estado == compromiso.estado:
                error = 'El compromiso ya se encuentra en ese estado.'
            elif not puede_gestionar_compromiso(request, compromiso) or nuevo_estado not in compromiso.estados_disponibles:
                error = 'El compromiso está bloqueado para cambios de estado.'
            else:
                estado_anterior = compromiso.estado
                if nuevo_estado == Compromiso.ESTADO_REALIZADO:
                    validar_envio_compromiso(compromiso)
                    compromiso.programacion_id = compromiso.item.programacion_id
                Compromiso.objects.filter(pk=compromiso_id).update(
                    estado=nuevo_estado, programacion_id=compromiso.programacion_id, version=F('version') + 1,
                )
                CompromisoAvance.objects.create(
                    compromiso=compromiso,
                    estado=nuevo_estado,
                    observacion=observacion,
                    usuario=request.user,
                )
                registrar_evento(
                    'Cambio de estado de compromiso', request=request, identificador_objetivo=str(compromiso_id),
                    valor_antiguo=estado_anterior, valor_nuevo=nuevo_estado,
                )
    except ValidationError as exc:
        error = exc.messages[0]

    if es_ajax:
        context = _contexto_tubo(request)
        if request.POST.get('vista') == 'tabla' or request.GET.get('vista') == 'tabla':
            if error:
                respuesta = {'error': error}
                return JsonResponse(respuesta, status=404 if error == 'Compromiso no encontrado.' else 400)
            task = next((item for item in context['compromisos'] if item.pk == compromiso_id), None)
            context.update({'task': task, 'vista': 'tabla'})
            row_html = render_to_string('agenda_colectiva/_fila_compromiso.html', context, request=request)
            return JsonResponse({
                'row_html': row_html,
                'message': f'Estado del compromiso {compromiso_id} actualizado a {nuevo_estado}.',
            })
        respuesta = {
            'html': render_to_string('agenda_colectiva/_kanban_estado.html', context, request=request),
        }
        if error:
            respuesta['error'] = error
            return JsonResponse(respuesta, status=404 if error == 'Compromiso no encontrado.' else 400)
        respuesta['message'] = f'Estado del compromiso {compromiso_id} actualizado a {nuevo_estado}.'
        return JsonResponse(respuesta)

    if error:
        messages.error(request, error)
    else:
        messages.success(request, f'Estado del compromiso {compromiso_id} actualizado a {nuevo_estado}.')
    return redirect('tubo_tablero')


@capability_required('reasigna_compromisos')
@login_required
@require_POST
@transaction.atomic
def vista_reasignar_compromiso(request, compromiso_id):
    compromiso = Compromiso.objects.select_for_update().filter(
        pk__in=_compromisos_visibles(request).values('pk'), pk=compromiso_id,
    ).first()
    if compromiso is None:
        messages.error(request, 'Compromiso no encontrado.')
        return redirect('tubo_tablero')

    if not puede_gestionar_compromiso(request, compromiso) or not compromiso.editable or compromiso.estado == Compromiso.ESTADO_REALIZADO:
        raise PermissionDenied
    responsable_id = request.POST.get('responsable_id')
    nuevo_responsable = User.objects.filter(pk=responsable_id, is_active=True).first() if responsable_id else None

    if nuevo_responsable is None:
        messages.error(request, 'Asigna un usuario responsable al compromiso.')
        return redirect('tubo_tablero')

    if nuevo_responsable is not None and not es_vision_global(request.user):
        perfil = obtener_perfil(nuevo_responsable)
        if perfil.delegacion_id != compromiso.territorio_id:
            messages.error(request, 'No puedes reasignar a un usuario de otra delegación.')
            return redirect('tubo_tablero')

    Compromiso.objects.filter(pk=compromiso_id).update(
        responsable=nuevo_responsable, item=None, version=F('version') + 1,
    )
    registrar_evento('Compromiso reasignado', request=request, identificador_objetivo=str(compromiso_id))
    messages.success(request, f'Compromiso {compromiso_id} reasignado correctamente.')
    return redirect('tubo_tablero')


@role_permission_required('agenda.view')
def vista_resumen_colectivo(request):
    compromisos = list(_compromisos_del_tablero(request))
    total = len(compromisos)
    realizados = sum(1 for c in compromisos if c.estado == Compromiso.ESTADO_REALIZADO)
    pendientes = total - realizados
    porcentaje = round(realizados / total * 100, 2) if total else 100

    por_estado = [
        {'estado': etiqueta, 'total': sum(1 for c in compromisos if c.estado == clave)}
        for clave, etiqueta in Compromiso.ESTADOS
    ]

    agrupados = {}
    for compromiso in compromisos:
        nombre = compromiso.nombre_responsable
        fila = agrupados.setdefault(nombre, {'total': 0, 'realizados': 0, 'pendientes': 0})
        fila['total'] += 1
        if compromiso.estado == Compromiso.ESTADO_REALIZADO:
            fila['realizados'] += 1
        else:
            fila['pendientes'] += 1
    por_responsable = [{'nombre': nombre, **datos} for nombre, datos in sorted(agrupados.items())]

    actividades = aplicar_filtro_delegacion(
        request, ActividadApp.objects.all(), 'funcionario__delegacion',
    )
    return render(request, 'agenda_colectiva/resumen_colectivo.html', {
        'total': total,
        'realizados': realizados,
        'pendientes': pendientes,
        'porcentaje': porcentaje,
        'alert': porcentaje < 80,
        'compromisos': compromisos,
        'por_estado': por_estado,
        'por_responsable': por_responsable,
        'total_actividades': actividades.count(),
        'actividades_completadas': actividades.filter(
            estado=ActividadApp.ESTADO_APROBADA,
        ).count(),
    })
