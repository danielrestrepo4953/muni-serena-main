from django.db import migrations
from django.db.models import Q


def seed_permission(apps, schema_editor):
    Permission = apps.get_model('rolCRUDApp', 'permiso')
    Role = apps.get_model('rolCRUDApp', 'rol')
    RolePermission = apps.get_model('rolCRUDApp', 'RolPermiso')
    permission, _ = Permission.objects.using(schema_editor.connection.alias).get_or_create(
        codigo='actividades.verify_closed_period',
        defaults={
            'nombre': 'Verificar actividades de períodos cerrados',
            'descripcion': 'Autoriza cambiar el estado de actividades de períodos cerrados.',
            'activo': True,
        },
    )
    roles = Role.objects.using(schema_editor.connection.alias).filter(
        Q(tipo_rol='admin') | Q(nombre='Coordinador'),
    )
    for role in roles:
        RolePermission.objects.using(schema_editor.connection.alias).get_or_create(
            rol=role,
            permiso=permission,
        )


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0020_seed_desempeno_adjust_permission')]
    operations = [migrations.RunPython(seed_permission, migrations.RunPython.noop)]
