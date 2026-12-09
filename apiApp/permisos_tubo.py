from rolCRUDApp.permisos import permisos_de_usuario

from .tubo import territorio_operativo_tubo


PERMISOS_TUBO = {
    'crear': 'Registrar compromisos',
    'editar': 'Editar compromisos',
    'mover': 'Cambiar estado de compromisos',
    'reasignar': 'Reasignar responsables',
    'retirar': 'Enviar compromisos a la papelera',
    'reenviar': 'Reenviar compromisos a revisión',
    'comentar_propios': 'Comentar en mis compromisos',
    'gestionar_comentarios': 'Gestionar comentarios de compromisos visibles',
    'adjuntar': 'Gestionar evidencias de compromisos visibles',
    'evidencias_propias': 'Gestionar evidencias de mis compromisos',
    'editar_propios': 'Editar mis compromisos',
    'mover_propios': 'Cambiar estado de mis compromisos',
    'retirar_propios': 'Enviar mis compromisos a la papelera',
    'retirar_adjuntos': 'Retirar adjuntos de compromisos',
    'buscar_vecinos': 'Buscar vecinos en el Tubo',
    'crear_vecino': 'Registrar vecinos desde el Tubo',
    'vincular_actividad': 'Consultar actividades de origen en el Tubo',
}


ACCIONES_PROPIAS = {
    'editar': 'editar_propios',
    'mover': 'mover_propios',
    'retirar': 'retirar_propios',
    'adjuntar': 'evidencias_propias',
    'retirar_adjuntos': 'evidencias_propias',
}


def permiso_tubo(request, accion):
    if not hasattr(request, '_permisos_tubo'):
        request._permisos_tubo = permisos_de_usuario(request.user)
    codigo = 'movil.social' if accion == 'social' else f'movil.tubo_{accion}'
    return request._permisos_tubo is None or codigo in request._permisos_tubo


def permiso_compromiso(request, compromiso, accion):
    if permiso_tubo(request, accion):
        return True
    if accion == 'retirar_adjuntos' and permiso_tubo(request, 'adjuntar'):
        return True
    propia = ACCIONES_PROPIAS.get(accion)
    return bool(propia and compromiso.responsable_id == request.user.pk and permiso_tubo(request, propia))


def edicion_permitida_por_estado(request, compromiso):
    return not compromiso.es_historico and (compromiso.editable or permiso_tubo(request, 'editar'))


def puede_comentar(request, compromiso):
    return not compromiso.es_historico and (
        permiso_tubo(request, 'gestionar_comentarios')
        or (compromiso.responsable_id == request.user.pk and permiso_tubo(request, 'comentar_propios'))
    )


def acciones_compromiso(request, compromiso):
    if not territorio_operativo_tubo(request.user, compromiso.territorio_id):
        return []
    tiene_transiciones = bool(compromiso.estados_disponibles)
    acciones = [
        accion for accion, disponible in (
            ('editar', edicion_permitida_por_estado(request, compromiso)),
            ('mover', tiene_transiciones),
            ('retirar', tiene_transiciones),
            ('reasignar', tiene_transiciones),
            ('reenviar', compromiso.editable and compromiso.estado == compromiso.ESTADO_REALIZADO
             and compromiso.revision == compromiso.REVISION_CORRECCION),
            ('adjuntar', compromiso.editable),
        )
        if disponible and permiso_compromiso(request, compromiso, accion)
    ]
    if puede_comentar(request, compromiso):
        acciones.append('comentar')
    return acciones
