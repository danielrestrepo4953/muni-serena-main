from django.db import migrations


ESCRITURAS = {
    'crear': 'Registrar actividades',
    'editar_propias': 'Editar mis actividades',
    'editar_visibles': 'Editar actividades visibles',
    'retirar_propias': 'Enviar mis actividades a la papelera',
    'retirar_visibles': 'Enviar actividades visibles a la papelera',
    'retirar_aprobadas': 'Enviar actividades aprobadas a la papelera',
    'evidencias_propias': 'Gestionar evidencias de mis actividades',
    'evidencias_visibles': 'Gestionar evidencias de actividades visibles',
    'asignar_funcionario': 'Registrar o reasignar actividades a otro funcionario',
    'elegir_delegacion': 'Elegir otra delegación para registrar actividades',
    'vincular_compromisos_ajenos': 'Vincular actividades a compromisos de otras cuentas',
    'buscar_vecinos': 'Buscar vecinos desde actividades',
    'crear_vecinos': 'Registrar vecinos desde actividades',
}

def registrar(apps, schema_editor):
    permisos = apps.get_model('rolCRUDApp', 'permiso').objects.using(schema_editor.connection.alias)
    for accion, nombre in ESCRITURAS.items():
        permisos.get_or_create(
            codigo=f'movil.actividades_{accion}', defaults={'nombre': nombre, 'activo': True},
        )


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0029_permisos_actividades_moviles')]
    operations = [migrations.RunPython(registrar, migrations.RunPython.noop)]
