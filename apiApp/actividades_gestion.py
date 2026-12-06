from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone

from ActividadesApp.forms import ActividadForm
from ActividadesApp.models import Actividad, EvidenciaActividad
from ActividadesApp.services import enviar_actividad_a_papelera
from agenda_colectiva.models import Compromiso
from auditoriaApp.services import registrar_evento
from configurarMetasApp.models import periodo_vigente
from ficha_desempeno.models import Funcionario
from gestion_institucional.models import Delegacion
from loginApp.security import delegacion_de
from sgr_project.utils import nombre_de_usuario
from vecinosApp.forms import VecinoForm
from vecinosApp.models import Vecino
from vecinosApp.views import _filtro_busqueda_vecinos

from .actividades import actividades_consultadas, datos_actividad, version_actividad
from .permisos_actividades import PERMISO, VISION_GLOBAL, acciones_actividad, permiso_actividad, tiene_permiso
from .tubo import id_tubo
from .tubo_gestion import (
    ErrorTubo, catalogo_paginado, cuerpo, datos_vecino, endpoint, opciones, validar_error_campos,
)


RELACIONES = ('delegacion', 'funcionario', 'vecino', 'item', 'compromiso')
CAMPOS = ('fecha', 'descripcion', *(f'{campo}_id' for campo in RELACIONES))
LIMITE_TANDA = 10


def exigir(request, accion):
    if not permiso_actividad(request, accion):
        raise ErrorTubo('permission_denied', 403)


def exigir_version(actividad, valor):
    actual = version_actividad(actividad)
    if valor != actual:
        raise ErrorTubo('version_conflict', version_actual=actual)


def version_cabecera(request):
    valor = request.headers.get('If-Match', '')
    return valor[1:-1] if valor.startswith('"') and valor.endswith('"') else None


def registro_para_accion(request, actividad_id, accion):
    consulta, periodos = actividades_consultadas(request)
    if request.method != 'GET':
        consulta = consulta.select_for_update()
    actividad = consulta.filter(pk=actividad_id).first()
    if actividad is None:
        raise ErrorTubo('not_found', 404)
    periodo = periodos[actividad.delegacion_efectiva_id]
    if periodo.estado != 'Activo':
        raise ErrorTubo('historical_record')
    if accion not in acciones_actividad(request, actividad, periodo):
        if hasattr(actividad, 'compromiso_revision_directa') or (
            accion != 'retirar' and actividad.estado in (Actividad.ESTADO_APROBADA, Actividad.ESTADO_CERRADA)
        ):
            raise ErrorTubo('invalid_transition')
        raise ErrorTubo('permission_denied', 403)
    return actividad, periodo


def valores_actividad(actividad=None):
    if actividad is None:
        return {'fecha': timezone.localdate(), 'descripcion': '', 'vecino_id': None, 'item_id': None, 'compromiso_id': None}
    return {
        'fecha': actividad.fecha, 'descripcion': actividad.descripcion,
        'delegacion_id': actividad.delegacion_id or actividad.funcionario.delegacion_id,
        'funcionario_id': actividad.funcionario_id, 'vecino_id': actividad.vecino_id,
        'item_id': actividad.item_id, 'compromiso_id': actividad.compromiso_id,
    }


def delegaciones_para_formulario(request, actividad=None):
    delegaciones = Delegacion.objects.filter(activo=True)
    if tiene_permiso(request, VISION_GLOBAL) and permiso_actividad(request, 'elegir_delegacion'):
        return delegaciones
    propia = delegacion_de(request.user)
    return delegaciones.filter(pk=(
        (actividad.delegacion_id or actividad.funcionario.delegacion_id)
        if actividad else getattr(propia, 'pk', None)
    ))


def delegacion_formulario(request, entrada, actividad=None):
    principal = delegacion_de(request.user)
    inicial = valores_actividad(actividad).get('delegacion_id', getattr(principal, 'pk', None))
    identificador = id_tubo(entrada.get('delegacion_id', inicial))
    delegaciones = delegaciones_para_formulario(request, actividad)
    if identificador is None:
        validar_error_campos({'delegacion_id': ['Selecciona una delegación activa.']})
    delegacion = delegaciones.filter(pk=identificador).first()
    if delegacion is None:
        raise ErrorTubo('not_found', 404)
    return delegacion, delegaciones


def delegacion_consulta_formulario(request, actividad=None):
    if actividad is None:
        return delegacion_formulario(request, request.GET)

    destinos = request.GET.getlist('delegacion_destino_id')
    if not destinos:
        return delegacion_formulario(request, {}, actividad)

    destino = id_tubo(destinos[0]) if len(destinos) == 1 else None
    if destino is None:
        validar_error_campos({'delegacion_destino_id': ['Selecciona un identificador de delegación válido.']})
    if destino != valores_actividad(actividad)['delegacion_id'] and not (
        tiene_permiso(request, VISION_GLOBAL) and permiso_actividad(request, 'elegir_delegacion')
    ):
        raise ErrorTubo('permission_denied', 403)
    return delegacion_formulario(request, {'delegacion_id': destino}, actividad)


def funcionarios_formulario(request, delegacion, actividad=None):
    funcionarios = Funcionario.objects.filter(delegacion=delegacion, cuenta__is_active=True)
    if not permiso_actividad(request, 'asignar_funcionario'):
        funcionarios = funcionarios.filter(cuenta=request.user)
    if actividad and delegacion.pk == valores_actividad(actividad)['delegacion_id']:
        funcionarios |= Funcionario.objects.filter(pk=actividad.funcionario_id)
    return funcionarios.select_related('cuenta').order_by('nombre', 'pk')


def compromisos_formulario(request, delegacion):
    compromisos = Compromiso.objects.filter(territorio=delegacion)
    if not permiso_actividad(request, 'vincular_compromisos_ajenos'):
        compromisos = compromisos.filter(responsable=request.user)
    return compromisos


def periodo_para_fecha(delegacion, fecha):
    periodo = periodo_vigente(delegacion=delegacion)
    if not periodo or not periodo.fecha_inicio or not periodo.fecha_fin or not periodo.fecha_inicio <= fecha <= periodo.fecha_fin:
        validar_error_campos({'fecha': ['Selecciona una fecha dentro del período vigente de la delegación.']})
    return periodo


def validar_cambios(request, entrada, actividad=None):
    valores = {**valores_actividad(actividad), **{k: v for k, v in entrada.items() if k in CAMPOS}}
    delegacion, _ = delegacion_formulario(request, valores, actividad)
    funcionarios = funcionarios_formulario(request, delegacion, actividad)
    id_funcionario = id_tubo(valores.get('funcionario_id'))
    funcionario = (
        funcionarios.filter(pk=id_funcionario).first() if 'funcionario_id' in valores else
        funcionarios.filter(cuenta=request.user).first()
    )
    if actividad and funcionario and funcionario.pk != actividad.funcionario_id:
        exigir(request, 'asignar_funcionario')
    if funcionario is None:
        validar_error_campos({'funcionario_id': ['Selecciona un funcionario autorizado con ficha en esta delegación.']})

    ids = {}
    for campo in ('vecino', 'item', 'compromiso'):
        clave = f'{campo}_id'
        valor = valores.get(clave)
        ids[campo] = id_tubo(valor)
        if valor is not None and ids[campo] is None:
            validar_error_campos({clave: ['Selecciona un identificador válido.']})

    compromisos = compromisos_formulario(request, delegacion)
    if actividad and actividad.compromiso_id and delegacion.pk == valores_actividad(actividad)['delegacion_id']:
        compromisos |= Compromiso.objects.filter(pk=actividad.compromiso_id, territorio=delegacion)
    compromiso = compromisos.filter(pk=ids['compromiso']).first() if ids['compromiso'] else None
    if ids['compromiso'] and compromiso is None:
        validar_error_campos({'compromiso_id': ['Selecciona un compromiso autorizado de esta delegación.']})
    vecinos = Vecino.objects.filter(territorio=delegacion)
    vecinos = vecinos.filter(Q(estado=True) | Q(pk=getattr(actividad, 'vecino_id', None)))
    if compromiso:
        ids['vecino'] = compromiso.vecino_padron_id
        if ids['vecino']:
            vecinos |= Vecino.objects.filter(pk=ids['vecino'], territorio=delegacion)
            if not vecinos.filter(pk=ids['vecino']).exists():
                validar_error_campos({'compromiso_id': ['El vecino del compromiso pertenece a otra delegación.']})

    form = ActividadForm({
        **ids, 'fecha': valores['fecha'], 'descripcion': valores['descripcion'],
        'delegacion': delegacion.pk, 'funcionario': funcionario.pk,
    }, instance=actividad, user=funcionario.cuenta, actor=request.user, funcionario=funcionario,
        delegacion_activa=delegacion, origen_movil=True)
    for campo, queryset in (
        ('delegacion', Delegacion.objects.filter(pk=delegacion.pk)), ('funcionario', funcionarios),
        ('compromiso', compromisos), ('vecino', vecinos), ('item', ActividadForm.items_disponibles(funcionario)),
    ):
        form.fields[campo].disabled = False
        form.fields[campo].queryset = queryset
    if not form.is_valid():
        validar_error_campos({
            f'{campo}_id' if campo in RELACIONES else campo: list(errores)
            for campo, errores in form.errors.items()
        })

    periodo = periodo_para_fecha(delegacion, form.cleaned_data['fecha'])
    return form, periodo


def guardar_actividad(request, actividad=None):
    if actividad is None:
        exigir(request, 'crear')
    entrada = cuerpo(request)
    if actividad is not None:
        exigir_version(actividad, entrada.get('version'))
    form, periodo = validar_cambios(request, entrada, actividad)
    try:
        guardada = form.save()
    except ValidationError as error:
        if hasattr(error, 'message_dict'):
            validar_error_campos({
                f'{campo}_id' if campo in RELACIONES else campo: mensajes
                for campo, mensajes in error.message_dict.items()
            })
        raise
    registrar_evento('Actividad actualizada' if actividad else 'Actividad registrada',
                     request=request, identificador_objetivo=str(guardada.pk))
    return JsonResponse({
        'ok': True, 'actividad': datos_actividad(request, guardada, periodo, detalle=True),
    }, status=200 if actividad else 201, headers={'Cache-Control': 'private, no-store'})


def actualizar_actividad(request, actividad_id):
    accion = 'retirar' if request.method == 'DELETE' else 'editar'
    actividad, _ = registro_para_accion(request, actividad_id, accion)
    if request.method == 'PATCH':
        return guardar_actividad(request, actividad)
    exigir_version(actividad, version_cabecera(request))
    enviar_actividad_a_papelera(actividad, request)
    return JsonResponse({'ok': True})


@endpoint('GET', permiso_base=PERMISO)
def formulario(request, actividad_id=None):
    actividad = None
    if actividad_id is None:
        exigir(request, 'crear')
    else:
        actividad, periodo = registro_para_accion(request, actividad_id, 'editar')
    if actividad is None and 'delegacion_id' not in request.GET and not getattr(delegacion_de(request.user), 'activo', False):
        delegaciones = delegaciones_para_formulario(request)
        if delegaciones.exists():
            return JsonResponse({
                'ok': True, 'valores': {**valores_actividad(), 'delegacion_id': None, 'funcionario_id': None},
                'acciones': ['crear'], 'version': None, 'campos_editables': ['delegacion_id'],
                'contacto': None, 'telefono': None,
                'catalogos': {
                    'delegaciones': opciones(delegaciones.order_by('nombre', 'pk'), lambda d: d.nombre),
                    'funcionarios': [], 'items': [],
                },
            }, headers={'Cache-Control': 'private, no-store'})
    delegacion, delegaciones = delegacion_consulta_formulario(request, actividad)
    funcionarios = funcionarios_formulario(request, delegacion, actividad)
    valores = valores_actividad(actividad)
    mismo_territorio = not actividad or valores['delegacion_id'] == delegacion.pk
    inicial = valores.get('funcionario_id') if mismo_territorio and actividad else None
    funcionario = (
        funcionarios.filter(pk=id_tubo(request.GET['funcionario_id'])).first()
        if 'funcionario_id' in request.GET else
        funcionarios.filter(pk=inicial).first() if inicial else funcionarios.filter(cuenta=request.user).first()
    )
    if funcionario is None and 'funcionario_id' in request.GET:
        validar_error_campos({'funcionario_id': ['Selecciona un funcionario autorizado.']})
    if not mismo_territorio:
        valores.update(vecino_id=None, compromiso_id=None)
    if not funcionario or funcionario.pk != inicial:
        valores['item_id'] = None
    valores.update(delegacion_id=delegacion.pk, funcionario_id=funcionario.pk if funcionario else None)
    campos = ['fecha', 'descripcion', 'item_id', 'compromiso_id', 'vecino_id']
    if permiso_actividad(request, 'asignar_funcionario'):
        campos.append('funcionario_id')
    if tiene_permiso(request, VISION_GLOBAL) and permiso_actividad(request, 'elegir_delegacion'):
        campos.append('delegacion_id')
    return JsonResponse({
        'ok': True, 'valores': valores, 'campos_editables': campos,
        'version': version_actividad(actividad) if actividad else None,
        'acciones': acciones_actividad(request, actividad, periodo) if actividad else ['crear'],
        'contacto': actividad.contacto if actividad and mismo_territorio else None,
        'telefono': actividad.telefono if actividad and mismo_territorio else None,
        'catalogos': {
            'delegaciones': opciones(delegaciones.order_by('nombre', 'pk'), lambda d: d.nombre),
            'funcionarios': opciones(funcionarios, lambda f: nombre_de_usuario(f.cuenta) if f.cuenta_id else f.nombre),
            'items': opciones(ActividadForm.items_disponibles(funcionario), lambda i: i.nombre),
        },
    }, headers={'Cache-Control': 'private, no-store'})


def delegacion_de_selector(request, entrada):
    actividad = None
    if 'actividad_id' in entrada:
        actividad, _ = registro_para_accion(request, id_tubo(entrada['actividad_id']), 'editar')
    else:
        exigir(request, 'crear')
    if request.method == 'GET':
        return delegacion_consulta_formulario(request, actividad)[0]
    return delegacion_formulario(request, entrada, actividad)[0]


@endpoint('GET', 'POST', permiso_base=PERMISO)
def vecinos(request):
    exigir(request, 'buscar_vecinos' if request.method == 'GET' else 'crear_vecinos')
    datos = request.GET if request.method == 'GET' else cuerpo(request)
    delegacion = delegacion_de_selector(request, datos)
    if request.method == 'POST':
        form = VecinoForm({**datos, 'territorio': delegacion.pk, 'estado': True},
                         delegacion_fija=delegacion, permitir_delegacion=False)
        if not form.is_valid():
            validar_error_campos({campo: list(errores) for campo, errores in form.errors.items()})
        vecino = form.save()
        registrar_evento('Vecino creado', request=request, identificador_objetivo=str(vecino.pk))
        return JsonResponse({'ok': True, 'vecino': datos_vecino(vecino)}, status=201,
                            headers={'Cache-Control': 'private, no-store'})
    consulta = request.GET.get('q', '').strip()
    resultados = Vecino.objects.filter(territorio=delegacion, estado=True)
    if consulta:
        resultados = resultados.filter(_filtro_busqueda_vecinos(consulta, solo_identidad=True)) if len(consulta) <= 150 else resultados.none()
    return catalogo_paginado(request, resultados.order_by('nombre', 'pk'), 10, datos_vecino)


@endpoint('GET', permiso_base=PERMISO)
def compromisos(request):
    delegacion = delegacion_de_selector(request, request.GET)
    resultados = compromisos_formulario(request, delegacion)
    consulta = request.GET.get('q', '').strip()
    if len(consulta) > 150:
        validar_error_campos({'q': ['La búsqueda admite hasta 150 caracteres.']})
    if consulta:
        folio = id_tubo(consulta.upper().removeprefix('COMP-').removeprefix('#').strip())
        resultados = resultados.filter(Q(vecino__icontains=consulta) | Q(pk=folio))
    return catalogo_paginado(request, resultados.order_by('fecha_compromiso', 'pk'), 15, lambda c: {
        'id': c.pk, 'folio': f'COMP-{c.pk}', 'vecino_id': c.vecino_padron_id,
        'contacto': c.vecino, 'telefono': c.telefono or None,
    })


def respuesta_evidencias(request, actividad, periodo, **extra):
    actividad.refresh_from_db()
    datos = datos_actividad(request, actividad, periodo)
    return JsonResponse({'ok': True, 'version': datos['version'], 'evidencias': datos['evidencias'], **extra})


@endpoint('POST', permiso_base=PERMISO)
def adjuntar(request, actividad_id):
    actividad, periodo = registro_para_accion(request, actividad_id, 'evidencias')
    exigir_version(actividad, request.POST.get('version'))
    archivos = request.FILES.getlist('archivos')
    if not 1 <= len(archivos) <= LIMITE_TANDA:
        validar_error_campos({'archivos': ['Selecciona entre 1 y 10 archivos.']})
    campo = ActividadForm.base_fields['evidencias']
    resultados = []
    for indice, archivo in enumerate(archivos):
        try:
            campo.clean(archivo)
        except ValidationError as error:
            resultados.append({'indice': indice, 'estado': 'rechazado', 'id': None, 'error': error.messages[0]})
            continue
        evidencia = EvidenciaActividad.objects.create(actividad=actividad, archivo=archivo, subido_por=request.user)
        registrar_evento('Evidencia de actividad cargada', request=request, identificador_objetivo=str(evidencia.pk))
        resultados.append({'indice': indice, 'estado': 'guardado', 'id': evidencia.pk, 'error': None})
    return respuesta_evidencias(request, actividad, periodo, resultados=resultados)


@endpoint('DELETE', permiso_base=PERMISO)
def retirar_adjunto(request, actividad_id, evidencia_id):
    actividad, periodo = registro_para_accion(request, actividad_id, 'evidencias')
    exigir_version(actividad, version_cabecera(request))
    evidencia = actividad.evidencias.filter(pk=evidencia_id).first()
    if evidencia is None:
        raise ErrorTubo('not_found', 404)
    archivo = evidencia.archivo
    evidencia.delete()
    transaction.on_commit(lambda: archivo.delete(save=False), robust=True)
    registrar_evento('Evidencia de actividad retirada', request=request, identificador_objetivo=str(evidencia_id))
    return respuesta_evidencias(request, actividad, periodo)
