from mimetypes import guess_type
from pathlib import PurePosixPath

from django.db.models import Q
from django.db.models.functions import Coalesce
from django.http import FileResponse, JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac

from ActividadesApp.models import Actividad
from configurarMetasApp.models import Periodo, periodo_vigente
from gestion_institucional.models import Delegacion
from gestorPeriodosApp.models import ProgramacionPeriodo
from gestorPeriodosApp.services import periodo_con_programacion
from rolCRUDApp.decorators import user_has_role_permission
from sgr_project.utils import nombre_de_usuario

from .permisos_alcance import puede_leer_global
from .permisos_actividades import PERMISO, VISION_GLOBAL, acciones_actividad
from .tubo import id_tubo
from .tubo_gestion import ErrorTubo, catalogo_paginado, endpoint, validar_error_campos



def alcance_actividades(request, *, lectura=False):
    alcance = request.GET.get('alcance', 'propio')
    ids = request.GET.getlist('delegacion_id')
    if (len(request.GET.getlist('alcance')) > 1 or alcance not in ('propio', 'delegacion', 'global')
            or (len(ids) != 1 if alcance == 'delegacion' else bool(ids))):
        raise ErrorTubo('invalid_scope', 400)
    delegaciones = Delegacion.objects.filter(activo=True)
    if alcance != 'propio':
        permiso = puede_leer_global if lectura else user_has_role_permission
        if not permiso(request.user, VISION_GLOBAL):
            raise ErrorTubo('permission_denied', 403)
        if alcance == 'delegacion':
            delegacion_id = id_tubo(ids[0])
            if delegacion_id is None:
                raise ErrorTubo('invalid_scope', 400)
            delegaciones = delegaciones.filter(pk=delegacion_id)
            if not delegaciones.exists():
                raise ErrorTubo('not_found', 404)
    return alcance, delegaciones


def periodos_legados():
    return Periodo.objects.exclude(pk__in=ProgramacionPeriodo.objects.values('periodo_id'))


def periodos_consultados(request, delegaciones):
    filtros = {campo: request.GET.getlist(campo) for campo in ('instancia_id', 'periodo_id')}
    presentes = {campo: valores for campo, valores in filtros.items() if valores}
    if not presentes:
        periodos = {}
        for delegacion in delegaciones:
            periodo = periodo_vigente(delegacion=delegacion)
            if periodo and periodo.fecha_inicio and periodo.fecha_fin and (
                periodo.fecha_inicio <= timezone.localdate() <= periodo.fecha_fin
            ):
                periodos[delegacion.pk] = periodo
        return periodos

    if not user_has_role_permission(request.user, VISION_GLOBAL):
        raise ErrorTubo('permission_denied', 403)
    if len(presentes) != 1:
        validar_error_campos({'periodo': ['Elige una instancia o un período histórico.']})
    campo, valores = next(iter(presentes.items()))
    identificador = id_tubo(valores[0]) if len(valores) == 1 else None
    if identificador is None:
        validar_error_campos({campo: ['Selecciona un identificador válido.']})
    if campo == 'instancia_id':
        cerradas = ProgramacionPeriodo.objects.filter(
            instancia_id=identificador, delegacion__in=delegaciones, estado=ProgramacionPeriodo.ESTADO_CERRADO,
        ).select_related('periodo')
        periodos = {p.delegacion_id: periodo_con_programacion(p) for p in cerradas}
    else:
        periodo = periodos_legados().filter(pk=identificador, estado=Periodo.ESTADO_CERRADO).first()
        periodos = {delegacion.pk: periodo for delegacion in delegaciones} if periodo else {}
    if not periodos:
        raise ErrorTubo('not_found', 404)
    return periodos


def actividades_consultadas(request, *, lectura=False):
    alcance, delegaciones = alcance_actividades(request, lectura=lectura)
    actividades = Actividad.objects.annotate(
        delegacion_efectiva_id=Coalesce('delegacion_id', 'funcionario__delegacion_id'),
    ).filter(
        Q(compromiso__isnull=True) | Q(compromiso__eliminado=False),
    )
    if alcance == 'propio':
        actividades = actividades.filter(cuenta=request.user)
        delegaciones = delegaciones.filter(pk__in=actividades.values('delegacion_efectiva_id'))
    periodos = periodos_consultados(request, delegaciones)
    filtro = Q(pk__in=[])
    for delegacion_id, periodo in periodos.items():
        programacion = getattr(periodo, 'programacion', None)
        if programacion:
            pertenece = Q(item__programacion_id=programacion.pk)
        else:
            pertenece = Q(item__programacion__isnull=True, item__item_meta__periodo_id=periodo.pk)
        if periodo.fecha_inicio and periodo.fecha_fin:
            pertenece |= Q(item__isnull=True, fecha__range=(periodo.fecha_inicio, periodo.fecha_fin))
        filtro |= Q(delegacion_efectiva_id=delegacion_id) & pertenece
    actividades = actividades.filter(filtro).select_related(
        'cuenta', 'funcionario__delegacion', 'delegacion', 'item',
    ).prefetch_related('evidencias').select_related('compromiso_revision_directa').order_by('-fecha', '-pk')
    return actividades, periodos


def datos_periodo(periodo):
    programacion = getattr(periodo, 'programacion', None)
    return {
        'id': periodo.pk,
        'instancia_id': programacion.instancia_id if programacion else None,
        'nombre': periodo.nombre, 'fecha_inicio': periodo.fecha_inicio, 'fecha_fin': periodo.fecha_fin,
        'estado': periodo.estado,
    }


def version_actividad(actividad):
    campos = (
        actividad.pk, actividad.fecha, actividad.descripcion, actividad.delegacion_id,
        actividad.cuenta_id, actividad.funcionario_id, actividad.vecino_id,
        actividad.contacto, actividad.telefono, actividad.item_id, actividad.compromiso_id,
        actividad.estado, actividad.verificado_en, actividad.observacion_verificacion,
        tuple(sorted(e.pk for e in actividad.evidencias.all())),
    )
    return salted_hmac('api.actividad.version', repr(campos), algorithm='sha256').hexdigest()


def datos_actividad(request, actividad, periodo, *, detalle=False):
    delegacion = actividad.delegacion or actividad.funcionario.delegacion
    datos = {
        'id': actividad.pk, 'fecha': actividad.fecha, 'descripcion': actividad.descripcion,
        'version': version_actividad(actividad), 'acciones': acciones_actividad(request, actividad, periodo),
        'propietario': {'id': actividad.cuenta_id, 'nombre': nombre_de_usuario(actividad.cuenta)},
        'delegacion': {'id': delegacion.pk, 'nombre': delegacion.nombre},
        'contacto': actividad.contacto,
        'item': {'id': actividad.item_id, 'nombre': actividad.item.nombre} if actividad.item_id else None,
        'periodo': datos_periodo(periodo),
        'compromiso': {'id': actividad.compromiso_id, 'folio': f'COMP-{actividad.compromiso_id}'}
        if actividad.compromiso_id else None,
        'estado': actividad.estado, 'comentario_verificador': actividad.observacion_verificacion,
        'codigo_evidencia': actividad.codigo_evidencia,
        'evidencias': [
            {'id': evidencia.pk, 'nombre': PurePosixPath(evidencia.archivo.name or '').name,
             'tipo_mime': guess_type(evidencia.archivo.name or '')[0], 'subido_en': evidencia.subido_en}
            for evidencia in actividad.evidencias.all()
        ],
    }
    if detalle:
        datos['telefono'] = actividad.telefono or None
        filtros = request.GET.copy()
        for campo in set(filtros) - {'alcance', 'delegacion_id', 'instancia_id', 'periodo_id'}:
            del filtros[campo]
        consulta = f'?{filtros.urlencode()}' if filtros else ''
        for evidencia in datos['evidencias']:
            ruta = reverse('api_actividad_archivo', args=(actividad.pk, evidencia['id']))
            evidencia['url'] = request.build_absolute_uri(ruta + consulta)
    return datos


@endpoint('GET', 'POST', permiso_base=PERMISO)
def listado(request):
    if request.method == 'POST':
        from .actividades_gestion import guardar_actividad

        return guardar_actividad(request)
    actividades, periodos = actividades_consultadas(request, lectura=True)
    return catalogo_paginado(
        request, actividades, 20,
        lambda actividad: datos_actividad(request, actividad, periodos[actividad.delegacion_efectiva_id]),
    )


def actividad_visible(request, actividad_id):
    actividades, periodos = actividades_consultadas(request, lectura=True)
    actividad = actividades.filter(pk=actividad_id).first()
    if actividad is None:
        raise ErrorTubo('not_found', 404)
    return actividad, periodos[actividad.delegacion_efectiva_id]


@endpoint('GET', 'PATCH', 'DELETE', permiso_base=PERMISO)
def detalle(request, actividad_id):
    if request.method != 'GET':
        from .actividades_gestion import actualizar_actividad

        return actualizar_actividad(request, actividad_id)
    actividad, periodo = actividad_visible(request, actividad_id)
    return JsonResponse({
        'ok': True,
        'actividad': datos_actividad(request, actividad, periodo, detalle=True),
    }, headers={'Cache-Control': 'private, no-store'})


@endpoint('GET', permiso_base=PERMISO)
def archivo(request, actividad_id, evidencia_id):
    actividad, _ = actividad_visible(request, actividad_id)
    evidencia = next((e for e in actividad.evidencias.all() if e.pk == evidencia_id), None)
    if evidencia is None or not evidencia.archivo:
        raise ErrorTubo('not_found', 404)
    try:
        archivo_guardado = evidencia.archivo.open('rb')
    except FileNotFoundError:
        raise ErrorTubo('not_found', 404) from None
    return FileResponse(
        archivo_guardado, as_attachment=True, filename=PurePosixPath(evidencia.archivo.name).name,
        headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'},
    )


@endpoint('GET', permiso_base=PERMISO)
def catalogos(request):
    if not puede_leer_global(request.user, VISION_GLOBAL):
        raise ErrorTubo('permission_denied', 403)
    alcance, delegaciones = alcance_actividades(request, lectura=True)
    puede_historial = user_has_role_permission(request.user, VISION_GLOBAL)
    cerradas = ProgramacionPeriodo.objects.filter(
        delegacion__in=delegaciones, estado=ProgramacionPeriodo.ESTADO_CERRADO,
    ).select_related('periodo').order_by('-fecha_inicio', '-pk')
    if not puede_historial:
        cerradas = cerradas.none()
    instancias = {}
    for programacion in cerradas:
        instancias.setdefault(programacion.instancia_id, datos_periodo(periodo_con_programacion(programacion)))
    historicos = [*instancias.values(), *(
        datos_periodo(periodo) for periodo in periodos_legados().filter(estado=Periodo.ESTADO_CERRADO)
    )] if puede_historial else []
    historicos.sort(key=lambda p: (p['fecha_inicio'] is not None, p['fecha_inicio'], p['id']), reverse=True)
    return JsonResponse({
        'ok': True,
        'delegaciones': list(delegaciones.order_by('nombre', 'pk').values('id', 'nombre')),
        'periodos': historicos if alcance != 'propio' else [],
    }, headers={'Cache-Control': 'private, no-store'})
