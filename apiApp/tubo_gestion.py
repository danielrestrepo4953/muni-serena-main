import json
import mimetypes
from functools import wraps

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.paginator import EmptyPage, Paginator
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods

from ActividadesApp.models import Actividad
from agenda_colectiva.forms import CompromisoForm, etiqueta_gestion, vecino_id_de_actividad
from agenda_colectiva.models import Compromiso
from agenda_colectiva.services import (
    guardar_edicion_compromiso, mover_compromiso, reenviar_a_revision,
    tiene_evidencia_anterior,
)
from atencion_social.models import AtencionCaso, CasoSocial
from auditoriaApp.services import registrar_evento
from evidenciasApp.forms import FORMATOS_IMAGEN, validar_adjunto_compromiso
from evidenciasApp.models import Evidencia
from evidenciasApp.views import _guardar_archivo_evidencia
from loginApp.security import delegacion_de, es_vision_global, periodo_medicion_activo
from sgr_project.utils import nombre_de_usuario
from vecinosApp.forms import VecinoForm
from vecinosApp.models import Vecino
from vecinosApp.views import _filtro_busqueda_vecinos, _rut_visible

from .decorators import api_login_required, api_permission_required
from .permisos_tubo import edicion_permitida_por_estado, puede_comentar, permiso_compromiso, permiso_tubo
from .tubo import alcance_visible_tubo, compromisos_tubo_moviles, delegacion_principal_activa, delegaciones_visibles_tubo, id_tubo, territorio_operativo_tubo
from .views import datos_delegacion, serializar_tarjeta_tubo


class ErrorTubo(Exception):
    def __init__(self, codigo, status=409, **datos):
        self.respuesta = JsonResponse({'ok': False, 'error': codigo, **datos}, status=status)


def endpoint(*metodos, permiso_base='movil.tubo'):
    def decorar(funcion):
        @api_login_required
        @api_permission_required(permiso_base)
        @require_http_methods(metodos)
        @wraps(funcion)
        def ejecutar(request, *args, **kwargs):
            try:
                with transaction.atomic():
                    return funcion(request, *args, **kwargs)
            except ErrorTubo as exc:
                return exc.respuesta
            except ValidationError as exc:
                return JsonResponse({
                    'ok': False, 'error': exc.code or 'invalid_transition',
                    'mensaje': exc.messages[0],
                }, status=409)
        return ejecutar
    return decorar


def permiso(request, accion):
    return permiso_tubo(request, accion)


def exigir(request, accion):
    if not permiso(request, accion):
        raise ErrorTubo('permission_denied', 403)


def exigir_accion_compromiso(request, compromiso, accion):
    if not permiso_compromiso(request, compromiso, accion):
        raise ErrorTubo('permission_denied', 403)
    if accion == 'editar' and not edicion_permitida_por_estado(request, compromiso):
        raise ErrorTubo('invalid_transition')


def compromiso_visible(request, pk, *, lectura=False):
    consulta = compromisos_tubo_moviles(
        request, Compromiso.objects.all(), alcance=alcance_visible_tubo(request.user, lectura=lectura),
    )
    if request.method != 'GET':
        consulta = consulta.select_for_update()
    compromiso = consulta.filter(pk=pk).first()
    if compromiso is None:
        raise ErrorTubo('not_found', 404)
    return compromiso


def cuerpo(request):
    try:
        datos = json.loads(request.body)
    except (ValueError, UnicodeError):
        datos = None
    if not isinstance(datos, dict):
        raise ErrorTubo('invalid_json', 400)
    return datos


def version(compromiso, valor):
    if id_tubo(valor) != compromiso.version:
        raise ErrorTubo('version_conflict', version_actual=compromiso.version)


def version_delete(request, compromiso):
    valor = request.headers.get('If-Match', '')
    version(compromiso, valor[1:-1] if valor.startswith('"') and valor.endswith('"') else None)


def vigente(compromiso):
    if compromiso.es_historico:
        raise ErrorTubo('historical_record')


def validar_error_campos(campos):
    raise ErrorTubo('validation_error', 400, campos=campos)


def delegacion_visible(request, pk, *, lectura=False):
    delegacion = delegaciones_visibles_tubo(request.user, lectura=lectura).filter(pk=id_tubo(pk)).first()
    if delegacion is None:
        raise ErrorTubo('not_found', 404)
    return delegacion


@endpoint('GET')
def delegaciones(request):
    principal = delegacion_principal_activa(request.user)
    return JsonResponse({'ok': True, 'delegaciones': [
        {**datos_delegacion(d), 'es_principal': d == principal}
        for d in delegaciones_visibles_tubo(request.user, lectura=True).order_by('nombre', 'pk')
    ]})


@endpoint('GET')
def periodo_vigente(request, delegacion_id=None):
    delegacion = (delegacion_visible(request, delegacion_id, lectura=True) if delegacion_id is not None
                  else delegacion_principal_activa(request.user))
    periodo = periodo_medicion_activo(delegacion)
    return JsonResponse({
        'ok': True, 'delegacion': datos_delegacion(delegacion),
        'estado': 'disponible' if periodo else 'sin_periodo' if delegacion else 'sin_delegacion',
        'periodo': {
            'id': periodo.pk, 'nombre': periodo.nombre, 'fecha_inicio': periodo.fecha_inicio,
            'fecha_fin': periodo.fecha_fin, 'dias_restantes': periodo.dias_restantes,
        } if periodo else None,
    })


CAMPOS_IDS = {
    'vecino_id': 'vecino_registrado', 'territorio_id': 'territorio', 'responsable_id': 'responsable',
    'item_id': 'item', 'area_apoyo_id': 'area_apoyo', 'unidad_id': 'unidad',
    'caso_social_id': 'caso_social', 'gestion_social_id': 'etapa_social',
    'actividad_origen_id': 'actividad_origen',
}
CAMPOS_TEXTO = ('vecino', 'telefono', 'descripcion', 'fecha_compromiso')
CAMPOS_EXISTENTES = ('fecha_solicitud', 'tipo_tubo', 'ambito', 'mes_com', 'codigo_verificacion_foto')
ATRIBUTOS_IDS = {'vecino_id': 'vecino_padron_id', 'gestion_social_id': 'etapa_social_id'}


def valores_compromiso(compromiso):
    if compromiso is None:
        return {}
    return {
        **{campo: getattr(compromiso, ATRIBUTOS_IDS.get(campo, campo)) for campo in CAMPOS_IDS},
        **{campo: getattr(compromiso, campo) for campo in (*CAMPOS_TEXTO, *CAMPOS_EXISTENTES)},
    }


def detalle(request, compromiso):
    tarjeta = serializar_tarjeta_tubo(request, compromiso)
    ids = valores_compromiso(compromiso)
    return {
        **tarjeta, **{campo: ids[campo] for campo in CAMPOS_IDS}, 'telefono': compromiso.telefono,
        'vencido': compromiso.esta_vencido,
        'total_evidencias': len(tarjeta['evidencias']) + sum(len(a['evidencias']) for a in tarjeta['actividades']),
        'comentario_revision': compromiso.comentario_revision,
        'item': compromiso.item.nombre if compromiso.item_id else None,
        'area_apoyo': compromiso.area_apoyo.nombre if compromiso.area_apoyo_id else None,
        'caso_social': f'Caso #{compromiso.caso_social_id}' if compromiso.caso_social_id else None,
        'gestion_social': etiqueta_gestion(compromiso.etapa_social) if compromiso.etapa_social_id else None,
        'actividad_origen': f'ACT-{compromiso.actividad_origen_id}' if compromiso.actividad_origen_id else None,
        'bloqueos': {accion: 'historical_record' for accion in
                     ('editar', 'mover', 'retirar', 'reasignar', 'reenviar', 'adjuntar', 'comentar')}
        if compromiso.es_historico else {},
    }


def datos_formulario(request, entrada, compromiso=None):
    valores = {**valores_compromiso(compromiso), **{
        campo: entrada[campo] for campo in (*CAMPOS_IDS, *CAMPOS_TEXTO) if campo in entrada
    }}
    principal = delegacion_principal_activa(request.user)
    valores.setdefault('territorio_id', principal.pk if principal else None)
    valores.setdefault('responsable_id', request.user.pk)
    for campo in CAMPOS_IDS:
        valor = valores.get(campo)
        if valor is not None and id_tubo(valor) is None:
            validar_error_campos({campo: ['Selecciona un identificador válido.']})
        valores[campo] = id_tubo(valor)
    for campo in CAMPOS_TEXTO:
        if campo in entrada and not isinstance(entrada[campo], str):
            validar_error_campos({campo: ['Ingresa un texto válido.']})
    responsable_anterior = compromiso.responsable_id if compromiso else request.user.pk
    cambia_responsable = valores['responsable_id'] != responsable_anterior
    cambia_territorio = bool(compromiso and valores['territorio_id'] != compromiso.territorio_id)
    if cambia_responsable:
        exigir(request, 'reasignar')
    conservar_responsable = bool(compromiso and not cambia_responsable and not cambia_territorio)
    for campo, accion in (('caso_social_id', 'social'), ('gestion_social_id', 'social'),
                          ('actividad_origen_id', 'vincular_actividad')):
        if campo in entrada and valores[campo] != getattr(compromiso, ATRIBUTOS_IDS.get(campo, campo), None):
            exigir(request, accion)
    territorio = delegacion_visible(request, valores['territorio_id'])
    if cambia_territorio and not cambia_responsable:
        actual = compromiso.responsable
        if not actual or not actual.is_active or not (
            delegacion_de(actual) == territorio or es_vision_global(actual)
        ):
            validar_error_campos({'responsable_id': ['Selecciona un responsable autorizado para la nueva delegación.']})
    datos = {campo: valores.get(campo) or '' for campo in (*CAMPOS_TEXTO, *CAMPOS_EXISTENTES)}
    datos.update({campo: valores[id_] for id_, campo in CAMPOS_IDS.items()})
    datos['version'] = compromiso.version if compromiso else None
    form = CompromisoForm(
        datos, instance=compromiso, user=request.user, delegacion_fija=territorio,
        restringir=alcance_visible_tubo(request.user) == 'local',
        permiso_accion=lambda accion: permiso(request, accion),
        conservar_responsable=conservar_responsable,
    )
    if compromiso and 'vecino_id' in entrada and valores['vecino_id'] is None:
        form.instance.vecino_padron = None
    form.fields['territorio'].queryset = delegaciones_visibles_tubo(request.user)
    form.fields['vecino_registrado'].queryset = form.fields['vecino_registrado'].queryset.filter(territorio=territorio)
    return form, valores


def validar_formulario(form):
    errores = form.errors
    if isinstance(form, CompromisoForm) and 'actividad_origen' in form.changed_data:
        actividad = form.cleaned_data.get('actividad_origen')
        if actividad and not actividad_con_contacto(actividad):
            form.add_error('actividad_origen', 'La actividad no tiene nombre y teléfono de contacto completos.')
    if errores:
        inverso = {campo: nombre for nombre, campo in CAMPOS_IDS.items()}
        validar_error_campos({inverso.get(campo, campo): list(mensajes) for campo, mensajes in errores.items()})


@endpoint('POST')
def crear(request):
    exigir(request, 'crear')
    form, _ = datos_formulario(request, cuerpo(request))
    validar_formulario(form)
    compromiso = form.save(commit=False)
    compromiso.creado_por = request.user
    compromiso.estado = Compromiso.ESTADO_INGRESADO
    if compromiso.item_id:
        compromiso.programacion_id = compromiso.item.programacion_id
    compromiso.save()
    registrar_evento('Compromiso creado', request=request, identificador_objetivo=str(compromiso.pk))
    return JsonResponse({'ok': True, 'compromiso': detalle(request, compromiso)}, status=201)


@endpoint('GET', 'PATCH', 'DELETE')
def registro(request, pk):
    compromiso = compromiso_visible(request, pk, lectura=request.method == 'GET')
    if request.method == 'GET':
        return JsonResponse({'ok': True, 'compromiso': detalle(request, compromiso)})
    vigente(compromiso)
    if request.method == 'DELETE':
        exigir_accion_compromiso(request, compromiso, 'retirar')
        version_delete(request, compromiso)
        if not compromiso.estados_disponibles:
            raise ErrorTubo('invalid_transition')
        compromiso.delete(user=request.user)
        registrar_evento('Compromiso eliminado (recuperable)', request=request, identificador_objetivo=str(pk))
        return JsonResponse({'ok': True})
    exigir_accion_compromiso(request, compromiso, 'editar')
    datos = cuerpo(request)
    version(compromiso, datos.get('version'))
    anterior = Compromiso.objects.get(pk=pk)
    form, _ = datos_formulario(request, datos, compromiso)
    validar_formulario(form)
    guardar_edicion_compromiso(form.save(commit=False), anterior, request)
    return JsonResponse({'ok': True, 'compromiso': detalle(request, compromiso)})


@endpoint('POST')
def mover(request, pk):
    compromiso = compromiso_visible(request, pk)
    vigente(compromiso)
    exigir_accion_compromiso(request, compromiso, 'mover')
    datos = cuerpo(request)
    version(compromiso, datos.get('version'))
    observacion = datos.get('observacion', '')
    if not isinstance(observacion, str) or len(observacion) > 2000:
        validar_error_campos({'observacion': ['Escribe hasta 2000 caracteres.']})
    mover_compromiso(compromiso, datos.get('estado'), observacion, request)
    return JsonResponse({'ok': True, 'compromiso': detalle(request, compromiso)})


@endpoint('POST')
def reenviar(request, pk):
    exigir(request, 'reenviar')
    compromiso = compromiso_visible(request, pk)
    vigente(compromiso)
    version(compromiso, cuerpo(request).get('version'))
    reenviar_a_revision(compromiso, request)
    return JsonResponse({'ok': True, 'compromiso': detalle(request, compromiso)})


@endpoint('POST')
def reasignar(request, pk):
    exigir(request, 'reasignar')
    compromiso = compromiso_visible(request, pk)
    vigente(compromiso)
    datos = cuerpo(request)
    version(compromiso, datos.get('version'))
    if not compromiso.estados_disponibles:
        raise ErrorTubo('invalid_transition')
    responsables = get_user_model().objects.filter(is_active=True)
    if alcance_visible_tubo(request.user) == 'local':
        responsables = responsables.filter(security_profile__delegacion_id=compromiso.territorio_id)
    responsable = responsables.filter(pk=id_tubo(datos.get('responsable_id'))).first()
    if not responsable:
        validar_error_campos({'responsable_id': ['Selecciona un responsable activo y autorizado.']})
    compromiso.responsable = responsable
    compromiso.item = None
    compromiso.save(update_fields=['responsable', 'item', 'version'])
    registrar_evento('Compromiso reasignado', request=request, identificador_objetivo=str(pk))
    return JsonResponse({'ok': True, 'compromiso': detalle(request, compromiso)})


def opciones(queryset, etiqueta=str):
    return [{'id': obj.pk, 'nombre': etiqueta(obj)} for obj in queryset]


@endpoint('GET')
def formulario(request, pk=None):
    compromiso = None
    if pk is None:
        exigir(request, 'crear')
    else:
        compromiso = compromiso_visible(request, pk)
        vigente(compromiso)
        exigir_accion_compromiso(request, compromiso, 'editar')
    form, valores = datos_formulario(request, {
        campo: request.GET[campo] for campo in ('territorio_id', 'responsable_id') if campo in request.GET
    }, compromiso)
    responsable_id = valores['responsable_id']
    territorio_id = valores['territorio_id']
    responsables = form.fields['responsable'].queryset
    if responsable_id is not None and not responsables.filter(pk=responsable_id).exists():
        validar_error_campos({'responsable_id': ['Selecciona un responsable autorizado.']})
    items = form.fields['item'].queryset.filter(
        funcionario__cuenta_id=responsable_id, funcionario__delegacion_id=territorio_id,
        programacion__delegacion_id=territorio_id,
    )
    asignables = set(form.responsables_asignables.values_list('pk', flat=True))
    campos_editables = [
        nombre for nombre, campo in CAMPOS_IDS.items()
        if not form.fields[campo].disabled and (
            nombre not in ('caso_social_id', 'gestion_social_id') or permiso(request, 'social')
        ) and (nombre != 'actividad_origen_id' or permiso(request, 'vincular_actividad'))
    ]
    return JsonResponse({
        'ok': True, 'valores': valores, 'campos_editables': [*CAMPOS_TEXTO, *campos_editables],
        'catalogos': {
            'territorios': opciones(form.fields['territorio'].queryset.order_by('nombre'), lambda d: d.nombre),
            'responsables': [
                {'id': cuenta.pk, 'nombre': nombre_de_usuario(cuenta), 'solo_conservar': cuenta.pk not in asignables}
                for cuenta in responsables
            ],
            'items': opciones(items, lambda item: item.nombre),
            'areas_apoyo': opciones(form.fields['area_apoyo'].queryset, lambda area: area.nombre),
            'unidades': opciones(form.fields['unidad'].queryset, lambda unidad: unidad.nombre),
        },
    })


def datos_vecino(vecino):
    return {
        'id': vecino.pk, 'nombre': vecino.nombre, 'rut': _rut_visible(vecino.rut),
        'telefono': vecino.telefono, 'territorio_id': vecino.territorio_id,
    }


def territorio_formulario(request, valores):
    principal = delegacion_principal_activa(request.user)
    return delegacion_visible(request, valores.get('territorio_id', principal.pk if principal else None))


def catalogo_paginado(request, queryset, por_pagina, serializar):
    numero = id_tubo(request.GET.get('pagina', '1'))
    if numero is None:
        validar_error_campos({'pagina': ['Ingresa un número de página positivo.']})
    try:
        pagina = Paginator(queryset, por_pagina).page(numero)
    except EmptyPage:
        raise ErrorTubo('not_found', 404)
    return JsonResponse({
        'ok': True,
        'resultados': [serializar(objeto) for objeto in pagina],
        'paginacion': {
            'pagina': pagina.number,
            'por_pagina': por_pagina,
            'siguiente': pagina.next_page_number() if pagina.has_next() else None,
        },
    }, headers={'Cache-Control': 'private, no-store'})


@endpoint('GET', 'POST')
def vecinos(request):
    exigir(request, 'buscar_vecinos' if request.method == 'GET' else 'crear_vecino')
    datos = request.GET if request.method == 'GET' else cuerpo(request)
    territorio = territorio_formulario(request, datos)
    if request.method == 'GET':
        consulta = request.GET.get('q', '').strip()
        resultados = Vecino.objects.filter(territorio=territorio, estado=True)
        if consulta:
            resultados = resultados.filter(_filtro_busqueda_vecinos(consulta)) if 2 <= len(consulta) <= 150 else resultados.none()
        return catalogo_paginado(request, resultados.order_by('nombre', 'pk'), 10, datos_vecino)
    form = VecinoForm({**datos, 'territorio': territorio.pk, 'estado': True},
                     delegacion_fija=territorio, permitir_delegacion=False)
    validar_formulario(form)
    vecino = form.save()
    registrar_evento('Vecino creado', request=request, identificador_objetivo=str(vecino.pk))
    return JsonResponse({'ok': True, 'vecino': datos_vecino(vecino)}, status=201)


@endpoint('GET')
def casos(request):
    exigir(request, 'social')
    territorio = territorio_formulario(request, request.GET)
    consulta = request.GET.get('q', '').strip()
    resultados = CasoSocial.objects.filter(delegacion=territorio)
    if consulta:
        from atencion_social.views import filtro_busqueda_casos

        resultados = resultados.filter(filtro_busqueda_casos(consulta)) if len(consulta) <= 150 else resultados.none()
    return catalogo_paginado(
        request, resultados.order_by('-pk'), 15,
        lambda caso: {'id': caso.pk, 'nombre': f'Caso #{caso.pk} · {caso.nombre_vecino}'},
    )


@endpoint('GET')
def contacto_caso(request, caso_id):
    exigir(request, 'social')
    territorio = territorio_formulario(request, request.GET)
    caso = CasoSocial.objects.filter(pk=caso_id, delegacion=territorio).first()
    if caso is None:
        raise ErrorTubo('not_found', 404)
    return JsonResponse({
        'ok': True,
        'contacto': {
            'id': caso.pk, 'vecino_id': caso.vecino_id, 'vecino_nombre': caso.nombre_vecino,
            'telefono': caso.telefono or None,
        },
    }, headers={'Cache-Control': 'private, no-store'})


@endpoint('GET')
def gestiones(request, caso_id):
    exigir(request, 'social')
    caso = CasoSocial.objects.filter(
        pk=caso_id, delegacion__in=delegaciones_visibles_tubo(request.user),
    ).first()
    if caso is None:
        raise ErrorTubo('not_found', 404)
    return JsonResponse({'ok': True, 'resultados': opciones(
        AtencionCaso.objects.filter(caso=caso).order_by('etapa'), etiqueta_gestion,
    )})


def actividad_con_contacto(actividad):
    return bool((actividad.contacto or '').strip() and (actividad.telefono or '').strip())


@endpoint('GET')
def actividades(request):
    exigir(request, 'vincular_actividad')
    territorio = territorio_formulario(request, request.GET)
    responsable_id = id_tubo(request.GET.get('responsable_id', request.user.pk))
    if responsable_id != request.user.pk:
        exigir(request, 'reasignar')
    consulta = request.GET.get('q', '').strip()
    actividades = Actividad.objects.filter(delegacion=territorio, cuenta_id=responsable_id).select_related(
        'compromiso__caso_social',
    )
    if consulta:
        actividades = actividades.filter(Q(descripcion__icontains=consulta) | Q(codigo_evidencia__icontains=consulta))
    return JsonResponse({'ok': True, 'resultados': [
        {
            'id': actividad.pk, 'nombre': f'ACT-{actividad.pk} · {actividad.descripcion}',
            'vecino_nombre': actividad.contacto or None, 'telefono': actividad.telefono or None,
            'vecino_id': vecino_id_de_actividad(actividad),
            'seleccionable': actividad_con_contacto(actividad),
        }
        for actividad in actividades.order_by('-fecha', '-pk')[:15]
    ]}, headers={'Cache-Control': 'private, no-store'})


def puede_retirar_comentario(request, compromiso, comentario):
    return territorio_operativo_tubo(request.user, compromiso.territorio_id) and puede_comentar(request, compromiso) and (
        permiso(request, 'gestionar_comentarios') or comentario.autor_id == request.user.pk
    )


def datos_comentario(request, compromiso, comentario):
    return {
        'id': comentario.pk,
        'autor': {'id': comentario.autor_id, 'nombre': nombre_de_usuario(comentario.autor)}
        if comentario.autor_id else None,
        'fecha': comentario.creado_en, 'texto': comentario.contenido,
        'puede_retirar': puede_retirar_comentario(request, compromiso, comentario),
    }


@endpoint('GET', 'POST')
def comentarios(request, pk):
    compromiso = compromiso_visible(request, pk, lectura=request.method == 'GET')
    if request.method == 'GET':
        return JsonResponse({'ok': True, 'comentarios': [
            datos_comentario(request, compromiso, c) for c in compromiso.comentarios.select_related('autor')
        ]})
    vigente(compromiso)
    if not puede_comentar(request, compromiso):
        raise ErrorTubo('permission_denied', 403)
    texto = cuerpo(request).get('texto')
    if not isinstance(texto, str) or not 1 <= len(texto.strip()) <= 2000:
        validar_error_campos({'texto': ['Escribe entre 1 y 2000 caracteres.']})
    comentario = compromiso.comentarios.create(autor=request.user, contenido=texto.strip())
    registrar_evento('Comentario de compromiso agregado', request=request, identificador_objetivo=str(pk))
    return JsonResponse({'ok': True, 'comentario': datos_comentario(request, compromiso, comentario)}, status=201)


@endpoint('DELETE')
def retirar_comentario(request, pk, comentario_id):
    compromiso = compromiso_visible(request, pk)
    vigente(compromiso)
    comentario = compromiso.comentarios.filter(pk=comentario_id).first()
    if comentario is None:
        raise ErrorTubo('not_found', 404)
    if not puede_retirar_comentario(request, compromiso, comentario):
        raise ErrorTubo('permission_denied', 403)
    comentario.delete(user=request.user)
    registrar_evento('Comentario de compromiso retirado', request=request, identificador_objetivo=str(pk))
    return JsonResponse({'ok': True})


def protege_ultima_evidencia(compromiso):
    return (
        compromiso.estado == Compromiso.ESTADO_REALIZADO
        and compromiso.evidencias.count() == 1
        and not tiene_evidencia_anterior(compromiso)
    )


def datos_adjunto(request, pk, origen, titulo, url, puede_retirar=False):
    return {
        'id': pk, 'origen': origen, 'titulo': titulo, 'url': request.build_absolute_uri(url) if url else None,
        'tipo_mime': mimetypes.guess_type(url)[0] if url else None, 'puede_retirar': puede_retirar,
    }


@endpoint('GET', 'POST')
def evidencias(request, pk):
    compromiso = compromiso_visible(request, pk, lectura=request.method == 'GET')
    if request.method == 'GET':
        puede_retirar = (
            territorio_operativo_tubo(request.user, compromiso.territorio_id)
            and compromiso.editable and permiso_compromiso(request, compromiso, 'retirar_adjuntos')
            and not protege_ultima_evidencia(compromiso)
        )
        lista = [
            datos_adjunto(request, e.pk, 'compromiso', e.titulo, e.imagen_url, puede_retirar)
            for e in compromiso.evidencias.all()
        ]
        lista.extend(
            datos_adjunto(request, e.pk, 'actividad', e.archivo.name, e.archivo.url if e.archivo else None)
            for actividad in compromiso.actividades_app.prefetch_related('evidencias')
            for e in actividad.evidencias.all()
        )
        return JsonResponse({'ok': True, 'version': compromiso.version, 'evidencias': lista})
    vigente(compromiso)
    exigir_accion_compromiso(request, compromiso, 'adjuntar')
    version(compromiso, request.POST.get('version'))
    if not compromiso.editable:
        raise ErrorTubo('invalid_transition')
    archivos = request.FILES.getlist('imagen')
    if not 1 <= len(archivos) <= 10:
        validar_error_campos({'imagen': ['Selecciona entre una y diez fotografías.']})
    resultados = []
    guardadas = False
    for indice, archivo in enumerate(archivos):
        try:
            if archivo.name.rsplit('.', 1)[-1].lower() not in FORMATOS_IMAGEN:
                raise ValidationError('Selecciona una fotografía con formato admitido.')
            validar_adjunto_compromiso(archivo)
        except ValidationError as exc:
            resultados.append({'indice': indice, 'estado': 'rechazado', 'id': None, 'error': exc.messages[0]})
            continue
        evidencia = compromiso.evidencias.create(
            titulo=f'COMP-{pk}', compromiso=compromiso, delegacion=compromiso.territorio,
            responsable=nombre_de_usuario(request.user), subido_por=request.user,
            imagen=_guardar_archivo_evidencia(archivo), origen=Evidencia.ORIGEN_MOVIL,
        )
        registrar_evento('Evidencia cargada', request=request, identificador_objetivo=str(evidencia.pk))
        resultados.append({'indice': indice, 'estado': 'guardado', 'id': evidencia.pk, 'error': None})
        guardadas = True
    if guardadas:
        compromiso.save(update_fields=['version'])
    return JsonResponse({'ok': True, 'version': compromiso.version, 'resultados': resultados})


@endpoint('DELETE')
def retirar_evidencia(request, pk, evidencia_id):
    compromiso = compromiso_visible(request, pk)
    vigente(compromiso)
    exigir_accion_compromiso(request, compromiso, 'retirar_adjuntos')
    version_delete(request, compromiso)
    if not compromiso.editable:
        raise ErrorTubo('invalid_transition')
    evidencia = compromiso.evidencias.filter(pk=evidencia_id).first()
    if evidencia is None:
        raise ErrorTubo('not_found', 404)
    if protege_ultima_evidencia(compromiso):
        raise ErrorTubo('evidence_required')
    evidencia.delete(user=request.user)
    compromiso.save(update_fields=['version'])
    registrar_evento('Evidencia eliminada (recuperable)', request=request, identificador_objetivo=str(evidencia_id))
    return JsonResponse({'ok': True, 'version': compromiso.version})
