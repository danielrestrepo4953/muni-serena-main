from django.db import migrations
from django.db.models import Q


def seed_permission(apps, schema_editor):
    Permission = apps.get_model('rolCRUDApp', 'permiso')
    Role = apps.get_model('rolCRUDApp', 'rol')
    RolePermission = apps.get_model('rolCRUDApp', 'RolPermiso')
    permission, _ = Permission.objects.using(schema_editor.connection.alias).get_or_create(
        codigo='desempeno.adjust',
        defaults={
            'nombre': 'Aplicar ajustes de desempeño',
            'descripcion': 'Autoriza registrar y revertir felicitaciones y penalizaciones.',
            'activo': True,
        },
    )
    roles = Role.objects.using(schema_editor.connection.alias).filter(
        Q(tipo_rol='admin') | Q(nombre__in=('Delegado', 'Coordinador')),
    )
    for role in roles:
        RolePermission.objects.using(schema_editor.connection.alias).get_or_create(
            rol=role,
            permiso=permission,
        )


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0019_seed_calificaciones')]
    operations = [migrations.RunPython(seed_permission, migrations.RunPython.noop)]