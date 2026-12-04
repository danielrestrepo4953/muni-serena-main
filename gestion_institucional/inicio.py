"""Panel de Inicio: un dashboard específico por rol, con saludo y tareas pendientes.

Cada rol ve el panel correspondiente a su tarea de máximo rango. El Alcalde y el
Coordinador comparten el panel de dirección y coordinación. Los conteos respetan
el aislamiento por delegación de la cuenta (visión global solo para Alcalde/Admin).
"""

from datetime import timedelta

from django.db.models import Count
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from agenda_colectiva.models import Compromiso
from atencion_social.models import CasoSocial
from evidenciasApp.models import Evidencia
from ActividadesApp.models import Actividad as ActividadApp
from ficha_desempeno.models import Funcionario
from gestion_institucional.models import Delegacion
from loginApp.models import SecurityProfile
from loginApp.security import aplicar_filtro_delegacion, delegacion_activa_de, delegacion_filtro
from rolCRUDApp.decorators import user_has_role_permission
from rolCRUDApp.context_processors import navigation_modules
from rolCRUDApp.models import rol
from sgr_project.clima import obtener_clima
from sgr_project.validators import normalizar_texto
from vecinosApp.models import JuntaVecinal, Vecino

DIAS_PROXIMO_VENCIMIENTO = 7

PRECEDENCIA = ['direccion', 'administrador', 'delegado', 'verificador', 'funcionario']

PERFILES = {
    'direccion': {
        'titulo': 'Panel de dirección y coordinación',
        'descripcion': 'Visión municipal para el Alcalde y el Coordinador: seguimiento de la gestión y del avance comunal.',
        'badge': 'Alcalde / Coordinador',
    },
    'administrador': {
        'titulo': 'Panel de administración del sistema',
        'descripcion': 'Gestión de cuentas, roles y control general del sistema.',
        'badge': 'Administrador',
    },
    'delegado': {
        'titulo': 'Panel de gestión territorial',
        'descripcion': 'Gestión de tu delegación: atenciones, casos, vecinos y juntas vecinales.',
        'badge': 'Delegado',
    },
    'funcionario': {
        'titulo': 'Panel de gestión diaria',
        'descripcion': 'Tus actividades de desempeño y la atención directa a los vecinos.',
        'badge': 'Funcionario',
    },
    'verificador': {
        'titulo': 'Panel de verificación de evidencias',
        'descripcion': 'Revisión y validación de los respaldos fotográficos del sistema.',
        'badge': 'Verificador',
    },
}

ACCESOS = [
    ('delegaciones', 'Delegaciones', 'delegaciones_lista', 'bi-geo-alt'),
    ('desempeno', 'Fichas de desempeño', 'ficha_personal_lista', 'bi-clipboard-data'),
    ('actividades', 'Actividades', 'actividades_app_lista', 'bi-list-check'),
    ('agenda', 'Tubo', 'tubo_tablero', 'bi-kanban'),
    ('social', 'Atención social', 'lista_casos', 'bi-people'),
    ('evidencias', 'Evidencias', 'dashboard_evidencias', 'bi-image'),
    ('metas', 'Metas', 'periodos_lista', 'bi-bullseye'),
    ('catalogos', 'Tipos de atención', 'tipos_lista', 'bi-tags'),
    ('vecinos', 'Vecinos', 'vecinos_lista', 'bi-person-lines-fill'),
    ('juntas', 'Juntas vecinales', 'juntas_lista', 'bi-diagram-3'),
    ('calificaciones', 'Calificaciones tributarias', 'calificaciones_lista', 'bi-calculator'),
    ('usuarios', 'Usuarios', 'usuarios_lista', 'bi-person-badge'),
    ('roles', 'Roles y permisos', 'inicio_rolCRUD', 'bi-shield-lock'),
    ('auditoria', 'Auditoría', 'registros_auditoria', 'bi-clock-history'),
    ('resumen', 'Resumen del alcalde', 'resumen_general', 'bi-file-earmark-bar-graph'),
    ('reportes', 'Reportes', 'reportes', 'bi-graph-up'),
]


def saludo_del_dia():
    hora = timezone.localtime().hour
    if 6 <= hora < 12:
        return 'Buenos días'
    if 12 <= hora < 20:
        return 'Buenas tardes'
    return 'Buenas noches'


def perfil_de(user):
    """Clave del panel que corresponde a la cuenta (su rol de máximo rango)."""
    if user.is_superuser:
        return 'administrador'

    from rolCRUDApp.models import UserRole

    claves = set()
    for nombre in UserRole.objects.filter(user=user, rol__estado=True).values_list('rol__nombre', flat=True):
        clave = normalizar_texto(nombre)
        if 'alcalde' in clave or 'coordinador' in clave:
            claves.add('direccion')
        elif 'administrador' in clave:
            claves.add('administrador')
        elif 'delegado' in clave:
            claves.add('delegado')
        elif 'verificador' in clave:
            claves.add('verificador')
        elif 'funcionario' in clave:
            claves.add('funcionario')
    for perfil in PRECEDENCIA:
        if perfil in claves:
            return perfil
    return 'funcionario'


def _delegaciones_visibles(request):
    qs = Delegacion.objects.filter(activo=True)
    delegacion = delegacion_filtro(request)
    if delegacion is not None:
        qs = qs.filter(pk=delegacion.pk)
    return qs


def _metricas(request, entradas):
    return [
        {'etiqueta': etiqueta, 'valor': valor, 'icono': icono}
        for permiso, etiqueta, valor, icono in entradas
        if user_has_role_permission(request.user, permiso)
    ]


def _tarea(titulo, detalle, url, icono, cantidad, url_query=''):
    return {
        'titulo': titulo,
        'detalle': detalle,
        'url': url,
        'url_query': url_query,
        'icono': icono,
        'cantidad': cantidad,
    }


def _porcentaje(realizados, total):
    return f'{round(realizados / total * 100, 1)}%' if total else '100%'


def _compromisos(request):
    return aplicar_filtro_delegacion(request, Compromiso.objects.all(), 'territorio')


def _evidencias(request):
    return aplicar_filtro_delegacion(request, Evidencia.objects.all(), 'delegacion')


def _casos(request):
    return aplicar_filtro_delegacion(request, CasoSocial.objects.all(), 'delegacion')


def _limite_vencimiento():
    return timezone.localdate() + timedelta(days=DIAS_PROXIMO_VENCIMIENTO)


def _panel_direccion(request):
    compromisos = _compromisos(request)
    evidencias = _evidencias(request)
    casos = _casos(request)
    total = compromisos.count()
    realizados = compromisos.filter(estado=Compromiso.ESTADO_REALIZADO).count()
    por_vencer = compromisos.filter(
        estado__in=[Compromiso.ESTADO_INGRESADO, Compromiso.ESTADO_PENDIENTE, Compromiso.ESTADO_EN_PROCESO],
        fecha_compromiso__gte=timezone.localdate(),
        fecha_compromiso__lte=_limite_vencimiento(),
    ).count()
    pendientes_validar = evidencias.filter(estado=Evidencia.ESTADO_PENDIENTE).count()
    sin_atencion = casos.annotate(n=Count('atenciones')).filter(n=0).count()

    metricas = _metricas(request, [
        ('delegaciones.view', 'Delegaciones activas', _delegaciones_visibles(request).count(), 'bi-geo-alt'),
        ('social.view', 'Casos sociales', casos.count(), 'bi-people'),
        ('agenda.view', 'Compromisos', total, 'bi-kanban'),
        ('agenda.view', 'Cumplimiento comunal', _porcentaje(realizados, total), 'bi-graph-up-arrow'),
        ('evidencias.view', 'Evidencias por validar', pendientes_validar, 'bi-image'),
    ])
    tareas = [
        _tarea('Evidencias pendientes de validación', 'Revisa y valida los respaldos cargados.', 'dashboard_evidencias', 'bi-image', pendientes_validar),
        _tarea(f'Compromisos por vencer (≤ {DIAS_PROXIMO_VENCIMIENTO} días)', 'Asegura el cumplimiento dentro del plazo.', 'tubo_tablero', 'bi-kanban', por_vencer, '?vence=proximos'),
        _tarea('Casos sociales sin atención', 'Registra la primera atención de cada caso.', 'lista_casos', 'bi-people', sin_atencion),
    ]
    return metricas, tareas


def _panel_administrador(request):
    from django.contrib.auth import get_user_model

    User = get_user_model()
    usuarios = aplicar_filtro_delegacion(
        request, User.objects.filter(is_superuser=False), 'security_profile__delegacion',
    )
    sin_verificar = SecurityProfile.objects.filter(user__in=usuarios, correo_verificado=False).count()
    sin_rol = usuarios.filter(asignaciones_roles__isnull=True).count()
    pendientes_validar = _evidencias(request).filter(estado=Evidencia.ESTADO_PENDIENTE).count()

    metricas = _metricas(request, [
        ('usuarios.view', 'Usuarios', usuarios.count(), 'bi-person-badge'),
        ('roles.view', 'Roles activos', rol.objects.filter(estado=True).count(), 'bi-shield-lock'),
        ('delegaciones.view', 'Delegaciones activas', _delegaciones_visibles(request).count(), 'bi-geo-alt'),
        ('usuarios.view', 'Cuentas por verificar', sin_verificar, 'bi-envelope-exclamation'),
        ('evidencias.view', 'Evidencias por validar', pendientes_validar, 'bi-image'),
    ])
    tareas = [
        _tarea('Cuentas sin verificar correo', 'Completa la verificación de esas cuentas.', 'usuarios_lista', 'bi-envelope-exclamation', sin_verificar),
        _tarea('Cuentas sin rol asignado', 'Asigna un rol para habilitar sus módulos.', 'usuarios_lista', 'bi-person-dash', sin_rol),
        _tarea('Evidencias pendientes de validación', 'Supervisa la cola de validación.', 'dashboard_evidencias', 'bi-image', pendientes_validar),
    ]
    return metricas, tareas


def _panel_delegado(request):
    casos = _casos(request)
    compromisos = _compromisos(request)
    por_vencer = compromisos.filter(
        estado__in=[Compromiso.ESTADO_INGRESADO, Compromiso.ESTADO_PENDIENTE, Compromiso.ESTADO_EN_PROCESO],
        fecha_compromiso__gte=timezone.localdate(),
        fecha_compromiso__lte=_limite_vencimiento(),
    ).count()
    sin_atencion = casos.annotate(n=Count('atenciones')).filter(n=0).count()
    pendientes_validar = _evidencias(request).filter(estado=Evidencia.ESTADO_PENDIENTE).count()

    metricas = _metricas(request, [
        ('social.view', 'Casos sociales', casos.count(), 'bi-people'),
        ('vecinos.view', 'Vecinos', aplicar_filtro_delegacion(request, Vecino.objects.all(), 'territorio').count(), 'bi-person-lines-fill'),
        ('juntas.view', 'Juntas vecinales', aplicar_filtro_delegacion(request, JuntaVecinal.objects.all(), 'territorio').count(), 'bi-diagram-3'),
        ('desempeno.view', 'Funcionarios', aplicar_filtro_delegacion(request, Funcionario.objects.all(), 'delegacion').count(), 'bi-people-fill'),
    ])
    tareas = [
        _tarea(f'Compromisos por vencer (≤ {DIAS_PROXIMO_VENCIMIENTO} días)', 'Gestiona los compromisos de tu territorio.', 'tubo_tablero', 'bi-kanban', por_vencer, '?vence=proximos'),
        _tarea('Casos sociales sin atención', 'Registra la primera atención de cada caso.', 'lista_casos', 'bi-people', sin_atencion),
        _tarea('Evidencias pendientes', 'Sube o completa las evidencias de tus gestiones.', 'dashboard_evidencias', 'bi-image', pendientes_validar),
    ]
    return metricas, tareas


def _panel_funcionario(request):
    from ficha_desempeno.views import _calcular_desempeno_comun

    casos = _casos(request)
    mis_compromisos = Compromiso.objects.filter(responsable=request.user).exclude(
        estado=Compromiso.ESTADO_REALIZADO,
    )
    sin_atencion = casos.annotate(n=Count('atenciones')).filter(n=0).count()

    cumplimiento = 'Sin ficha de desempeño'
    ficha = Funcionario.objects.filter(cuenta=request.user).prefetch_related('items').first()
    if ficha is not None:
        cumplimiento = f"{_calcular_desempeno_comun(ficha)['cumplimiento']}%"

    metricas = _metricas(request, [
        ('actividades.view', 'Actividades registradas', aplicar_filtro_delegacion(request, ActividadApp.objects.all(), 'funcionario__delegacion').count(), 'bi-list-check'),
        ('social.view', 'Casos sociales', casos.count(), 'bi-people'),
        ('agenda.view', 'Mis compromisos pendientes', mis_compromisos.count(), 'bi-kanban'),
        ('desempeno.view', 'Mi cumplimiento', cumplimiento, 'bi-graph-up-arrow'),
    ])
    tareas = [
        _tarea('Mis compromisos pendientes', 'Avanza los compromisos que tienes asignados.', 'tubo_tablero', 'bi-kanban', mis_compromisos.count()),
        _tarea('Registrar actividades de desempeño', 'Suma tus gestiones del día a tus metas.', 'actividades_app_lista', 'bi-list-check', 0),
        _tarea('Casos sociales sin atención', 'Registra la primera atención de cada caso.', 'lista_casos', 'bi-people', sin_atencion),
    ]
    return metricas, tareas


def _panel_verificador(request):
    evidencias = _evidencias(request)
    pendientes = evidencias.filter(estado=Evidencia.ESTADO_PENDIENTE).count()
    aceptadas = evidencias.filter(estado=Evidencia.ESTADO_ACEPTADA).count()
    correccion = evidencias.filter(estado=Evidencia.ESTADO_CORRECCION).count()
    rechazadas = evidencias.filter(estado=Evidencia.ESTADO_RECHAZADA).count()

    metricas = _metricas(request, [
        ('evidencias.view', 'Evidencias por validar', pendientes, 'bi-hourglass-split'),
        ('evidencias.view', 'Aceptadas', aceptadas, 'bi-patch-check'),
        ('evidencias.view', 'Con corrección solicitada', correccion, 'bi-wrench-adjustable'),
        ('evidencias.view', 'Rechazadas', rechazadas, 'bi-x-octagon'),
    ])
    tareas = [
        _tarea('Evidencias por validar', 'Revisa la cola de respaldos pendientes.', 'dashboard_evidencias', 'bi-image', pendientes),
        _tarea('Evidencias con corrección solicitada', 'Verifica que se hayan subsanado.', 'dashboard_evidencias', 'bi-wrench-adjustable', correccion),
    ]
    return metricas, tareas


PERMISOS_TAREAS = {
    'dashboard_evidencias': 'evidencias.view',
    'tubo_tablero': 'agenda.view',
    'lista_casos': 'social.view',
    'usuarios_lista': 'usuarios.view',
    'actividades_app_lista': 'actividades.view',
}


PANELES = {
    'direccion': _panel_direccion,
    'administrador': _panel_administrador,
    'delegado': _panel_delegado,
    'funcionario': _panel_funcionario,
    'verificador': _panel_verificador,
}


def _accesos(nav_modules):
    accesos = []
    for clave, etiqueta, url, icono in ACCESOS:
        if clave not in nav_modules:
            continue
        try:
            href = reverse(url)
        except NoReverseMatch:
            continue
        accesos.append({'etiqueta': etiqueta, 'href': href, 'icono': icono})
    return accesos


def construir_contexto(request):
    perfil = perfil_de(request.user)
    metricas, tareas = PANELES[perfil](request)
    nav_modules = navigation_modules(request).get('nav_modules', set())
    tareas = [
        tarea for tarea in tareas
        if user_has_role_permission(request.user, PERMISOS_TAREAS[tarea['url']])
    ]
    delegacion = delegacion_activa_de(request) or delegacion_filtro(request)
    clima = None
    if delegacion is not None:
        latitud, longitud = delegacion.coordenadas
        clima = obtener_clima(latitud, longitud)
    return {
        'saludo': saludo_del_dia(),
        'nombre_usuario': request.user.get_full_name() or request.user.get_username(),
        'hoy': timezone.localdate(),
        'perfil_clave': perfil,
        'info_perfil': PERFILES[perfil],
        'metricas': metricas,
        'tareas': tareas,
        'accesos': _accesos(nav_modules),
        'clima': clima,
    }
