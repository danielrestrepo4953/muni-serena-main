from pathlib import PurePosixPath
from mimetypes import guess_type

from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.core.paginator import EmptyPage, Paginator
from django.db.models import Q, Value
from django.db.models.functions import Coalesce, Concat, NullIf, Trim
from django.http import FileResponse, JsonResponse
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect

from ActividadesApp.models import Actividad, periodo_de_actividad, programacion_de_actividad
from ActividadesApp.verificacion import registrar_verificacion_actividad
from agenda_colectiva.models import Compromiso
from agenda_colectiva.services import validar_envio_compromiso
from evidenciasApp.verificacion import programacion_activa, registrar_verificacion_compromiso
from gestion_institucional.models import Delegacion
from gestorPeriodosApp.models import ProgramacionPeriodo
from gestorPeriodosApp.services import periodo_con_programacion
from rolCRUDApp.decorators import user_has_role_permission
from sgr_project.utils import nombre_de_usuario

from .actividades import datos_periodo, version_actividad
from .decorators import api_json_required
from .permisos_verificacion import CONSULTAR, VERIFICAR, VERIFICAR_GLOBAL, VISION_GLOBAL
from .tubo import delegacion_principal_activa, id_tubo
from .tubo_gestion import ErrorTubo, cuerpo, endpoint, validar_error_campos
from .views import datos_delegacion


ESTADOS = {
    'actividades': {
        'pendiente': Actividad.ESTADO_PENDIENTE,
        'aprobada': Actividad.ESTADO_APROBADA,
        'rechazada': Actividad.ESTADO_RECHAZADA,
        'correccion': Actividad.ESTADO_CORRECCION,
    },
    'compromisos': {
        'pendiente': Compromiso.REVISION_PENDIENTE,
        'aprobada': Compromiso.REVISION_ACEPTADA,
        'rechazada': Compromiso.REVISION_RECHAZADA,
        'correccion': Compromiso.REVISION_CORRECCION,
    },
}


def delegaciones_autorizadas(request):
    delegaciones = Delegacion.objects.filter(activo=True)
    if user_has_role_permission(request.user, VISION_GLOBAL):
        return delegaciones
    principal = delegacion_principal_activa(request.user)
    return delegaciones.filter(pk=principal.pk) if principal else delegaciones.none()


@never_cache
@endpoint('GET', permiso_base=CONSULTAR)
def delegaciones(request):
    principal = delegacion_principal_activa(request.user)
    return JsonResponse({
        'ok': True,
        'principal': datos_delegacion(principal) if principal else None,
        'puede_global': user_has_role_permission(request.user, VISION_GLOBAL),
        'delegaciones': [datos_delegacion(d) for d in delegaciones_autorizadas(request).order_by('nombre', 'pk')],
    })


def alcance(request):
    valor = request.GET.get('alcance', 'local')
    ids = request.GET.getlist('delegacion_id')
    if len(request.GET.getlist('alcance')) > 1 or valor not in ('local', 'delegacion', 'global'):
        raise ErrorTubo('invalid_scope', 400)
    if len(ids) != int(valor == 'delegacion'):
        raise ErrorTubo('invalid_scope', 400)
    disponibles = delegaciones_autorizadas(request)
    if valor == 'local':
        principal = delegacion_principal_activa(request.user)
        return disponibles.filter(pk=principal.pk) if principal else disponibles.none()
    if not user_has_role_permission(request.user, VISION_GLOBAL):
        raise ErrorTubo('permission_denied', 403)
    if valor == 'delegacion':
        delegacion_id = id_tubo(ids[0])
        if delegacion_id is None:
            raise ErrorTubo('invalid_scope', 400)
        disponibles = disponibles.filter(pk=delegacion_id)
        if not disponibles.exists():
            raise ErrorTubo('not_found', 404)
    return disponibles


def registros(tipo, territorios):
    if tipo == 'actividades':
        return Actividad.objects.filter(
            delegacion__in=territorios, compromiso_revision_directa__isnull=True,
        ).filter(Q(compromiso_id=None) | Q(compromiso__eliminado=False))
    if tipo == 'compromisos':
        return Compromiso.objects.filter(
            territorio__in=territorios, eliminado=False,
            estado=Compromiso.ESTADO_REALIZADO, revision_por_actividad=False,
        )
    raise ErrorTubo('not_found', 404)


def registro_visible(request, tipo, pk):
    registro = registros(tipo, alcance(request)).filter(pk=pk).first()
    if registro is None:
        raise ErrorTubo('not_found', 404)
    return registro


def periodo_y_vigencia(tipo, registro):
    if tipo == 'compromisos':
        programacion = registro.programacion
        return periodo_con_programacion(programacion) if programacion else None, programacion_activa(programacion)
    periodo = periodo_de_actividad(registro)
    programacion = programacion_de_actividad(registro) or getattr(periodo, 'programacion', None)
    if programacion:
        periodo = periodo_con_programacion(programacion)
    vigente = programacion_activa(programacion) if programacion else bool(periodo and periodo.esta_vigente)
    return periodo, vigente


def contexto(tipo, registro):
    if tipo == 'actividades':
        return registro.delegacion, registro.estado, registro.codigo_evidencia
    return registro.territorio, registro.revision, f'COMP-{registro.pk}'


def puede_verificar(request, delegacion):
    if not user_has_role_permission(request.user, VERIFICAR):
        return False
    principal = delegacion_principal_activa(request.user)
    return delegacion == principal or (
        user_has_role_permission(request.user, VISION_GLOBAL)
        and user_has_role_permission(request.user, VERIFICAR_GLOBAL)
    )


def tarjeta(tipo, registro):
    delegacion, estado, codigo = contexto(tipo, registro)
    return {
        'id': registro.pk, 'tipo': tipo, 'codigo': codigo, 'descripcion': registro.descripcion,
        'folio': f'ACT-{registro.pk}' if tipo == 'actividades' else codigo,
        'delegacion': datos_delegacion(delegacion), 'estado': estado,
        'grupo': next((clave for clave, valor in ESTADOS[tipo].items() if valor == estado), None),
    }


@never_cache
@endpoint('GET', permiso_base=CONSULTAR)
def bandeja(request):
    tipo = request.GET.get('tipo', 'actividades')
    grupo = request.GET.get('estado', 'pendiente')
    pagina = id_tubo(request.GET.get('pagina', '1'))
    territorios = alcance(request)
    if tipo not in ESTADOS or grupo not in ESTADOS[tipo] or pagina is None:
        raise ErrorTubo('invalid_filter', 400)
    consulta = registros(tipo, territorios)
    q = request.GET.get('q', '').strip()
    campo = 'estado' if tipo == 'actividades' else 'revision'
    if len(q) > 150:
        raise ErrorTubo('invalid_query', 400)
    if q:
        territorio = 'delegacion' if tipo == 'actividades' else 'territorio'
        filtro = Q(descripcion__icontains=q) | Q(**{f'{territorio}__nombre__icontains': q})
        if tipo == 'actividades':
            filtro |= Q(codigo_evidencia__icontains=q) | Q(item__nombre__icontains=q) | Q(funcionario__nombre__icontains=q)
        else:
            consulta = consulta.alias(nombre_responsable=Coalesce(
                NullIf(Trim(Concat('responsable__first_name', Value(' '), 'responsable__last_name')), Value('')),
                'responsable__username',
            ))
            filtro |= Q(vecino__icontains=q) | Q(nombre_responsable__icontains=q) | Q(item__nombre__icontains=q)
        folio = id_tubo(q.upper().removeprefix('ACT-' if tipo == 'actividades' else 'COMP-'))
        if folio is not None:
            filtro |= Q(pk=folio)
        consulta = consulta.filter(filtro)
    totales = {
        clave: consulta.filter(**{campo: valor}).count() for clave, valor in ESTADOS[tipo].items()
    }
    consulta = consulta.filter(**{campo: ESTADOS[tipo][grupo]})
    consulta = consulta.select_related('delegacion' if tipo == 'actividades' else 'territorio')
    try:
        resultados = Paginator(consulta.order_by('-pk'), 20).page(pagina)
    except EmptyPage:
        raise ErrorTubo('not_found', 404)
    return JsonResponse({
        'ok': True, 'tipo': tipo, 'estado': grupo, 'totales': totales,
        'resultados': [tarjeta(tipo, registro) for registro in resultados],
        'paginacion': {'pagina': pagina, 'por_pagina': 20, 'total': totales[grupo],
                       'siguiente': resultados.next_page_number() if resultados.has_next() else None},
    })


def adjuntos(tipo, registro):
    if tipo == 'actividades':
        return [(e.pk, e.archivo.name, None, 'actividad') for e in registro.evidencias.all() if e.archivo]
    directos = [(e.pk, e.imagen, e.titulo, 'compromiso') for e in registro.evidencias.all() if e.imagen]
    actividades = Actividad.objects.filter(delegacion_id=registro.territorio_id).filter(
        Q(compromiso=registro) | Q(pk=registro.actividad_revision_anterior_id),
    )
    vinculados = [
        (e.pk, e.archivo.name, None, 'actividad')
        for actividad in actividades.prefetch_related('evidencias')
        for e in actividad.evidencias.all() if e.archivo
    ]
    return directos + vinculados


def detalle_json(request, tipo, registro):
    periodo, vigente = periodo_y_vigencia(tipo, registro)
    actividad = tipo == 'actividades'
    archivos = adjuntos(tipo, registro)
    decisiones = []
    if vigente and puede_verificar(request, contexto(tipo, registro)[0]):
        decisiones = ['rechazar', 'solicitar_correccion']
        if actividad and registro.item_id and archivos:
            decisiones.insert(0, 'aprobar')
        elif not actividad:
            try:
                validar_envio_compromiso(registro)
            except ValidationError:
                pass
            else:
                decisiones.insert(0, 'aprobar')
    return JsonResponse({'ok': True, 'registro': {
        **tarjeta(tipo, registro),
        'version': version_actividad(registro) if actividad else registro.version,
        'periodo': datos_periodo(periodo) if periodo else None, 'periodo_vigente': vigente,
        'item': registro.item.nombre if registro.item_id else None,
        'responsable': str(registro.funcionario) if actividad else nombre_de_usuario(registro.responsable) if registro.responsable_id else None,
        'comentario': registro.observacion_verificacion if actividad else registro.comentario_revision,
        'verificado_en': registro.verificado_en,
        'verificador': nombre_de_usuario(registro.verificador) if registro.verificador_id else None,
        'decisiones': decisiones,
        'evidencias': [
            {'id': eid, 'origen': origen, 'nombre': titulo or PurePosixPath(archivo).name,
             'tipo_mime': guess_type(archivo)[0],
             'url': request.build_absolute_uri(
                 reverse('api_verificacion_archivo', args=(tipo, registro.pk, origen, eid))
                 + ('?' + request.GET.urlencode() if request.GET else '')
             )}
            for eid, archivo, titulo, origen in archivos
        ],
    }})


@never_cache
@endpoint('GET', permiso_base=CONSULTAR)
def detalle(request, tipo, pk):
    return detalle_json(request, tipo, registro_visible(request, tipo, pk))


@never_cache
@endpoint('GET', permiso_base=CONSULTAR)
def archivo(request, tipo, pk, origen, evidencia_id):
    registro = registro_visible(request, tipo, pk)
    for eid, documento, _, fuente in adjuntos(tipo, registro):
        if eid == evidencia_id and fuente == origen:
            try:
                return FileResponse(default_storage.open(documento, 'rb'), as_attachment=True,
                                    filename=PurePosixPath(documento).name)
            except FileNotFoundError:
                break
    raise ErrorTubo('not_found', 404)


@never_cache
@endpoint('POST', permiso_base=CONSULTAR)
@csrf_protect
@api_json_required
def decision(request, tipo, pk):
    registro = registro_visible(request, tipo, pk)
    if not puede_verificar(request, contexto(tipo, registro)[0]):
        raise ErrorTubo('permission_denied', 403)
    es_actividad = tipo == 'actividades'
    programacion_id = None if es_actividad else registro.programacion_id
    if programacion_id:
        ProgramacionPeriodo.objects.select_for_update().get(pk=programacion_id)
    modelo = Actividad if es_actividad else Compromiso
    if not modelo.objects.select_for_update().filter(pk=pk).first():
        raise ErrorTubo('not_found', 404)
    registro = registro_visible(request, tipo, pk)
    if not puede_verificar(request, contexto(tipo, registro)[0]):
        raise ErrorTubo('permission_denied', 403)
    if not es_actividad and registro.programacion_id != programacion_id:
        raise ErrorTubo('version_conflict', version_actual=registro.version)
    if es_actividad:
        periodo = periodo_de_actividad(registro)
        programacion = programacion_de_actividad(registro) or getattr(periodo, 'programacion', None)
        if programacion:
            ProgramacionPeriodo.objects.select_for_update().get(pk=programacion.pk)
            registro = registro_visible(request, tipo, pk)
    if not periodo_y_vigencia(tipo, registro)[1]:
        raise ErrorTubo('period_not_active')
    datos = cuerpo(request)
    version = version_actividad(registro) if es_actividad else registro.version
    if type(datos.get('version')) is not type(version) or datos['version'] != version:
        raise ErrorTubo('version_conflict', version_actual=version)
    accion = datos.get('decision')
    if accion not in ('aprobar', 'rechazar', 'solicitar_correccion'):
        validar_error_campos({'decision': ['Selecciona una decisión válida.']})
    comentario = datos.get('comentario', '')
    if not isinstance(comentario, str) or len(comentario.strip()) > 2000:
        validar_error_campos({'comentario': ['Ingresa un texto de hasta 2000 caracteres.']})
    comentario = comentario.strip()
    if not es_actividad and accion != 'aprobar' and len(comentario) < 15:
        validar_error_campos({'comentario': ['Indica el motivo de la decisión (mínimo 15 caracteres).']})
    estado = ESTADOS[tipo][{'aprobar': 'aprobada', 'rechazar': 'rechazada', 'solicitar_correccion': 'correccion'}[accion]]
    if es_actividad:
        if accion == 'aprobar':
            if not registro.item_id:
                raise ErrorTubo('item_required')
            if not registro.evidencias.exists():
                raise ErrorTubo('evidence_required')
        registrar_verificacion_actividad(registro, estado, comentario, request.user, False)
    else:
        if accion == 'aprobar':
            validar_envio_compromiso(registro)
        registrar_verificacion_compromiso(registro, estado, comentario, request)
    registro.refresh_from_db()
    return detalle_json(request, tipo, registro)
