from rolCRUDApp.permisos import permisos_de_usuario

PERMISO = 'movil.actividades'
VISION_GLOBAL = 'movil.actividades_vision_global'
ESCRITURAS = {
    'crear': 'Registrar actividades',
    'editar_propias': 'Editar mis actividades',
    'editar_visibles': 'Editar actividades visibles',
    'retirar_propias': 'Enviar mis actividades a la papelera',
    'retirar_visibles': 'Enviar actividades visibles a la papelera',
    'retirar_aprobadas': 'Enviar actividades aprobadas a la papelera',
    'evidencias_propias': 'Gestionar evidencias de mis actividades',
    'evidencias_visibles': 'Gestionar evidencias de actividades visibles',
    'asignar_funcionario': 'Registrar o reasignar actividades a otro funcionario',
    'elegir_delegacion': 'Elegir otra delegación para registrar actividades',
    'vincular_compromisos_ajenos': 'Vincular actividades a compromisos de otras cuentas',
    'buscar_vecinos': 'Buscar vecinos desde actividades',
    'crear_vecinos': 'Registrar vecinos desde actividades',
}


def tiene_permiso(request, codigo):
    if not hasattr(request, '_permisos_actividades'):
        request._permisos_actividades = permisos_de_usuario(request.user)
    return request._permisos_actividades is None or codigo in request._permisos_actividades


def permiso_actividad(request, accion):
    return tiene_permiso(request, f'movil.actividades_{accion}')


def acciones_actividad(request, actividad, periodo):
    if request.GET.get('alcance', 'propio') != 'propio' and not tiene_permiso(request, VISION_GLOBAL):
        return []
    if periodo is None or periodo.estado != 'Activo' or hasattr(actividad, 'compromiso_revision_directa'):
        return []
    propia = actividad.cuenta_id == request.user.pk
    acciones = []
    editable = actividad.estado not in (actividad.ESTADO_APROBADA, actividad.ESTADO_CERRADA)
    for accion, permitido in (
        ('editar', editable),
        ('evidencias', editable),
        ('retirar', actividad.estado != actividad.ESTADO_APROBADA or (
            tiene_permiso(request, VISION_GLOBAL) and permiso_actividad(request, 'retirar_aprobadas')
        )),
    ):
        if permitido and (
            permiso_actividad(request, f'{accion}_visibles')
            or (propia and permiso_actividad(request, f'{accion}_propias'))
        ):
            acciones.append(accion)
    return acciones
