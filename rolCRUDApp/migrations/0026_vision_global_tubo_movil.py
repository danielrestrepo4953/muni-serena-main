from django.db import migrations


def registrar_permiso(apps, schema_editor):
    permisos = apps.get_model('rolCRUDApp', 'permiso').objects.using(schema_editor.connection.alias)
    permisos.get_or_create(
        codigo='movil.vision_global',
        defaults={
            'nombre': 'Consultar el Tubo móvil de todas las delegaciones',
            'descripcion': 'Permite consultar el Tubo móvil de todas las delegaciones activas.',
            'activo': True,
        },
    )


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0025_alcances_web')]
    operations = [migrations.RunPython(registrar_permiso, migrations.RunPython.noop)]
