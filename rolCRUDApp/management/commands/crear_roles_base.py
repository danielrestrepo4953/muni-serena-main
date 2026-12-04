from django.core.management.base import BaseCommand

from rolCRUDApp.models import RolPermiso, permiso, rol

TODOS = '__TODOS__'

ROLES = {
    'Alcalde': {
        'descripcion': 'Alcalde - vision y control total del sistema',
        'tipo_rol': 'admin',
        'permisos': TODOS,
        'capacidades': {
            'valida_evidencias': True, 'abrir_periodos': True, 'consultar_auditoria': True,
            'reasigna_compromisos': True, 'gestiona_trimestres': True,
        },
    },
    'Administrador': {
        'descripcion': 'Administrador del sistema',
        'tipo_rol': 'admin',
        'permisos': TODOS,
        'capacidades': {
            'valida_evidencias': True, 'abrir_periodos': True, 'consultar_auditoria': True,
            'reasigna_compromisos': True, 'gestiona_trimestres': True,
        },
    },
    'Coordinador': {
        'descripcion': 'Coordinador de servicios',
        'tipo_rol': 'user',
        'permisos': [
            'delegaciones.view', 'desempeno.view', 'desempeno.create', 'desempeno.edit',
            'desempeno.adjust',
            'actividades.verify_closed_period',
            'agenda.manage_all', 'agenda.view', 'agenda.create', 'agenda.edit', 'agenda.delete',
            'social.view', 'social.create', 'social.edit', 'social.delete',
            'evidencias.view', 'evidencias.create', 'evidencias.edit',
            'metas.view', 'metas.create', 'metas.edit', 'resumen.view',
            'catalogos.view', 'catalogos.create', 'catalogos.edit', 'catalogos.delete',
            'atenciones.view', 'atenciones.create', 'atenciones.edit', 'atenciones.delete',
            'vecinos.view', 'vecinos.create', 'vecinos.edit', 'vecinos.delete',
            'juntas.view', 'juntas.create', 'juntas.edit', 'juntas.delete',
            'actividades.view', 'actividades.create', 'actividades.edit', 'actividades.delete',
            'calificaciones.view', 'calificaciones.create', 'calificaciones.edit', 'calificaciones.delete',
            'reportes.view',
            'cartas.view', 'cartas.create', 'cartas.edit', 'cartas.delete',
            'calendario.view', 'calendario.create', 'calendario.edit', 'calendario.delete',
        ],
        'capacidades': {
            'valida_evidencias': True, 'abrir_periodos': True, 'consultar_auditoria': False,
            'reasigna_compromisos': True, 'gestiona_trimestres': True,
        },
    },
    'Delegado': {
        'descripcion': 'Delegado territorial',
        'tipo_rol': 'user',
        'permisos': [
            'delegaciones.view', 'desempeno.view', 'desempeno.create', 'desempeno.edit',
            'desempeno.adjust',
            'agenda.manage_delegation', 'agenda.view', 'agenda.create', 'agenda.edit', 'agenda.delete',
            'social.view', 'social.create', 'social.edit', 'social.delete',
            'catalogos.view', 'atenciones.view', 'atenciones.create', 'atenciones.edit',
            'vecinos.view', 'vecinos.create', 'vecinos.edit', 'reportes.view',
            'cartas.view', 'cartas.create', 'cartas.edit', 'cartas.delete',
            'calendario.view',
            'juntas.view', 'juntas.create', 'juntas.edit', 'juntas.delete',
            'evidencias.view', 'resumen.view',
            'actividades.view', 'actividades.create', 'actividades.edit', 'actividades.delete',
        ],
        'capacidades': {
            'valida_evidencias': False, 'abrir_periodos': False, 'consultar_auditoria': False,
            'reasigna_compromisos': True, 'gestiona_trimestres': False,
        },
    },
    'Funcionario': {
        'descripcion': 'Funcionario municipal',
        'tipo_rol': 'user',
        'permisos': [
            'desempeno.view', 'desempeno.create', 'desempeno.edit',
            'agenda.manage_own', 'agenda.view', 'agenda.create', 'agenda.edit',
            'social.view', 'social.create', 'social.edit',
            'catalogos.view', 'atenciones.view', 'atenciones.create',
            'vecinos.view', 'vecinos.create', 'reportes.view',
            'evidencias.view', 'evidencias.create',
            'juntas.view', 'actividades.view', 'actividades.create',
            'actividades.edit', 'actividades.delete',
        ],
        'capacidades': {
            'valida_evidencias': False, 'abrir_periodos': False, 'consultar_auditoria': False,
            'reasigna_compromisos': False, 'gestiona_trimestres': False,
        },
    },
    'Verificador': {
        'descripcion': 'Verificador de evidencias',
        'tipo_rol': 'user',
        'permisos': [
            'desempeno.view', 'agenda.view', 'evidencias.view', 'evidencias.create', 'evidencias.edit',
            'actividades.view', 'reportes.view',
        ],
        'capacidades': {
            'valida_evidencias': True, 'abrir_periodos': False, 'consultar_auditoria': False,
            'reasigna_compromisos': False, 'gestiona_trimestres': False,
        },
    },
}


class Command(BaseCommand):
    help = 'Crea o actualiza los roles base del SGR con sus permisos y capacidades (idempotente).'

    def handle(self, *args, **options):
        for nombre, config in ROLES.items():
            registro, creado = rol.objects.get_or_create(
                nombre=nombre,
                defaults={
                    'descripcion': config['descripcion'],
                    'tipo_rol': config['tipo_rol'],
                    'ambito_acceso': 'global',
                    'estado': True,
                },
            )
            funcion = {'Delegado': 'delegado', 'Funcionario': 'salida_delegado'}.get(nombre)
            if creado and funcion and not rol.objects.filter(funcion_institucional=funcion).exists():
                registro.funcion_institucional = funcion
                registro.save(update_fields=['funcion_institucional'])
            codigos = config['permisos']
            if codigos == TODOS:
                codigos = list(permiso.objects.filter(activo=True).exclude(codigo__startswith='movil.').values_list('codigo', flat=True))
            if config['tipo_rol'] == 'admin' and 'acceso.vision_global' not in codigos:
                codigos = [*codigos, 'acceso.vision_global']
            if nombre == 'Coordinador' and 'acceso.elegir_delegacion_vecinos' not in codigos:
                codigos = [*codigos, 'acceso.elegir_delegacion_vecinos']
            if nombre in ('Delegado', 'Coordinador') and 'social.editar_etapas_ajenas' not in codigos:
                codigos = [*codigos, 'social.editar_etapas_ajenas']
            nuevos = 0
            for codigo in codigos:
                permiso_obj = permiso.objects.filter(codigo=codigo).first()
                if permiso_obj:
                    _, asignado = RolPermiso.objects.get_or_create(rol=registro, permiso=permiso_obj)
                    nuevos += int(asignado)

            cambios = {}
            for capacidad, valor in config.get('capacidades', {}).items():
                if getattr(registro, capacidad) != valor:
                    setattr(registro, capacidad, valor)
                    cambios[capacidad] = valor
            if cambios:
                registro.save(update_fields=list(cambios))

            estado = 'creado' if creado else 'actualizado'
            self.stdout.write(f'{nombre}: {estado}, {nuevos} permisos nuevos, {len(cambios)} capacidades ajustadas')
        self.stdout.write(self.style.SUCCESS('Roles base listos.'))
