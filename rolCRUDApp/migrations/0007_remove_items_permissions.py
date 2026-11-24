from django.db import migrations


def remove_items_permissions(apps, schema_editor):
    RolPermiso = apps.get_model('rolCRUDApp', 'RolPermiso')
    Permiso = apps.get_model('rolCRUDApp', 'permiso')
    RolPermiso.objects.using(schema_editor.connection.alias).filter(
        permiso__codigo__startswith='items.'
    ).delete()
    Permiso.objects.using(schema_editor.connection.alias).filter(
        codigo__startswith='items.'
    ).delete()


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0006_seed_permission_catalog')]
    operations = [migrations.RunPython(remove_items_permissions, migrations.RunPython.noop)]
