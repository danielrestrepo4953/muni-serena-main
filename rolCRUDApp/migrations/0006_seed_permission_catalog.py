from django.db import migrations


PERMISSION_CATALOG = {
    'delegaciones': 'Delegaciones',
    'desempeno': 'Desempeño',
    'agenda': 'Agenda colectiva',
    'social': 'Atención social',
    'evidencias': 'Evidencias',
    'metas': 'Metas',
    'auditoria': 'Auditoría',
    'resumen': 'Resumen',
    'usuarios': 'Usuarios',
    'items': 'Ítems',
    'roles': 'Roles',
}
ACTIONS = {
    'view': 'Ver',
    'create': 'Crear',
    'edit': 'Editar',
    'delete': 'Eliminar',
    'manage': 'Administrar',
}


def seed_permissions(apps, schema_editor):
    Permission = apps.get_model('rolCRUDApp', 'permiso')
    for resource, resource_label in PERMISSION_CATALOG.items():
        for action, action_label in ACTIONS.items():
            Permission.objects.using(schema_editor.connection.alias).get_or_create(
                codigo=f'{resource}.{action}',
                defaults={
                    'nombre': f'{action_label} {resource_label.lower()}',
                    'descripcion': f'Autoriza a {action_label.lower()} {resource_label.lower()} en el módulo.',
                    'activo': True,
                },
            )


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0005_userrole')]
    operations = [migrations.RunPython(seed_permissions, migrations.RunPython.noop)]