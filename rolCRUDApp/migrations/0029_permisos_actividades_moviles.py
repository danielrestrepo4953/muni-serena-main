from django.db import migrations


def registrar_permisos(apps, schema_editor):
    permisos = apps.get_model('rolCRUDApp', 'permiso').objects.using(schema_editor.connection.alias)
    for codigo, nombre in (
        ('movil.actividades', 'Consultar Registro de Actividades móvil'),
        ('movil.actividades_vision_global', 'Consultar actividades e historial de todas las delegaciones en móvil'),
    ):
        permisos.get_or_create(codigo=codigo, defaults={'nombre': nombre, 'activo': True})


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0028_permisos_tubo_propios')]
    operations = [migrations.RunPython(registrar_permisos, migrations.RunPython.noop)]
