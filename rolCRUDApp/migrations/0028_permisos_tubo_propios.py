from django.db import migrations


PERMISOS_PROPIOS = {
    'movil.tubo_evidencias_propias': 'Gestionar evidencias de mis compromisos',
    'movil.tubo_editar_propios': 'Editar mis compromisos',
    'movil.tubo_mover_propios': 'Cambiar estado de mis compromisos',
    'movil.tubo_retirar_propios': 'Enviar mis compromisos a la papelera',
}


def registrar_permisos(apps, schema_editor):
    permisos = apps.get_model('rolCRUDApp', 'permiso').objects.using(schema_editor.connection.alias)
    for codigo, nombre in PERMISOS_PROPIOS.items():
        permisos.get_or_create(codigo=codigo, defaults={'nombre': nombre, 'activo': True})
    permisos.filter(codigo='movil.tubo_adjuntar').update(nombre='Gestionar evidencias de compromisos visibles')


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0027_gestion_tubo_movil')]
    operations = [migrations.RunPython(registrar_permisos, migrations.RunPython.noop)]
