from django.db import migrations


def registrar(apps, schema_editor):
    permisos = apps.get_model('rolCRUDApp', 'Permiso').objects.using(schema_editor.connection.alias)
    permisos.get_or_create(
        codigo='movil.vista_global',
        defaults={
            'nombre': 'Visión global móvil',
            'descripcion': 'Amplía la consulta territorial del Tubo y las actividades vigentes.',
            'activo': True,
        },
    )


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0031_bandeja_evidencias_movil')]
    operations = [migrations.RunPython(registrar, migrations.RunPython.noop)]
