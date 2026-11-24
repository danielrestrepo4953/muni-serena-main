from django.db import migrations


NUEVOS_MODULOS = {
    'catalogos': 'Catálogos',
    'vecinos': 'Vecinos',
    'reportes': 'Reportes',
}

ACTIONS = {
    'view': 'Ver',
    'create': 'Crear',
    'edit': 'Editar',
    'delete': 'Eliminar',
    'manage': 'Administrar',
}

# Módulos de solo lectura (no se pueden crear/editar/eliminar registros).
SOLO_LECTURA = {'reportes'}


def seed_permissions(apps, schema_editor):
    Permission = apps.get_model('rolCRUDApp', 'permiso')
    for resource, resource_label in NUEVOS_MODULOS.items():
        acciones = {'view'} if resource in SOLO_LECTURA else set(ACTIONS)
        for action in acciones:
            Permission.objects.using(schema_editor.connection.alias).get_or_create(
                codigo=f'{resource}.{action}',
                defaults={
                    'nombre': f'{ACTIONS[action]} {resource_label.lower()}',
                    'descripcion': f'Autoriza a {ACTIONS[action].lower()} {resource_label.lower()} en el módulo.',
                    'activo': True,
                },
            )


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0008_remove_rol_cambios_ultima_modificacion_and_more')]
    operations = [migrations.RunPython(seed_permissions, migrations.RunPython.noop)]
