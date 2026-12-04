from django.db import migrations


PERMISOS_TUBO = {
    'crear': 'Registrar compromisos',
    'editar': 'Editar compromisos',
    'mover': 'Cambiar estado de compromisos',
    'reasignar': 'Reasignar responsables',
    'retirar': 'Enviar compromisos a la papelera',
    'reenviar': 'Reenviar compromisos a revisión',
    'comentar_propios': 'Comentar en mis compromisos',
    'gestionar_comentarios': 'Gestionar comentarios de compromisos visibles',
    'adjuntar': 'Adjuntar fotografías a compromisos',
    'retirar_adjuntos': 'Retirar adjuntos de compromisos',
    'buscar_vecinos': 'Buscar vecinos en el Tubo',
    'crear_vecino': 'Registrar vecinos desde el Tubo',
    'vincular_actividad': 'Consultar actividades de origen en el Tubo',
}


def registrar_permisos(apps, schema_editor):
    permisos = apps.get_model('rolCRUDApp', 'permiso').objects.using(schema_editor.connection.alias)
    for accion, nombre in PERMISOS_TUBO.items():
        permisos.get_or_create(
            codigo=f'movil.tubo_{accion}',
            defaults={'nombre': nombre, 'activo': True},
        )


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0026_vision_global_tubo_movil')]
    operations = [migrations.RunPython(registrar_permisos, migrations.RunPython.noop)]
