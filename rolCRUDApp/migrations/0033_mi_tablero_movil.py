from django.db import migrations


def registrar(apps, schema_editor):
    permisos = apps.get_model('rolCRUDApp', 'Permiso').objects.using(schema_editor.connection.alias)
    permisos.get_or_create(
        codigo='movil.mi_tablero',
        defaults={
            'nombre': 'Consultar mi tablero móvil',
            'descripcion': 'Permite consultar el desempeño, compromisos y evidencias propios del período vigente.',
            'activo': True,
        },
    )


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0032_vista_global_movil')]
    operations = [migrations.RunPython(registrar, migrations.RunPython.noop)]
