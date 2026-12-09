from django.db import migrations


def registrar(apps, schema_editor):
    permisos = apps.get_model('rolCRUDApp', 'Permiso').objects.using(schema_editor.connection.alias)
    for codigo, nombre in (
        ('movil.evidencias_bandeja', 'Consultar bandeja de evidencias móvil'),
        ('movil.evidencias_verificar', 'Verificar actividades y compromisos desde móvil'),
        ('movil.evidencias_vision_global', 'Consultar bandeja móvil de todas las delegaciones'),
        ('movil.evidencias_verificar_global', 'Verificar desde móvil fuera de la delegación principal'),
    ):
        permisos.get_or_create(codigo=codigo, defaults={'nombre': nombre, 'activo': True})


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0030_escrituras_actividades_moviles')]
    operations = [migrations.RunPython(registrar, migrations.RunPython.noop)]
