from django.db import migrations


PERMISOS = (
    ('tubo', 'Consultar compromisos', 'agenda', 'view'),
    ('social', 'Consultar casos sociales', 'social', 'view'),
    ('subir_evidencias', 'Subir evidencias', 'evidencias', 'create'),
    ('validar_evidencias', 'Validar evidencias', 'evidencias', 'edit'),
)


def migrar_permisos(apps, schema_editor):
    alias = schema_editor.connection.alias
    permiso = apps.get_model('rolCRUDApp', 'permiso').objects.using(alias)
    asignaciones = apps.get_model('rolCRUDApp', 'RolPermiso').objects.using(alias)
    for accion, nombre, modulo, anterior in PERMISOS:
        nuevo, _ = permiso.get_or_create(
            codigo=f'movil.{accion}', defaults={'nombre': nombre, 'activo': True},
        )
        elegibles = asignaciones.filter(
            activo=True, permiso__activo=True,
            permiso__codigo__in=(f'{modulo}.{anterior}', f'{modulo}.manage'),
        )
        if accion == 'validar_evidencias':
            elegibles = elegibles.filter(rol__valida_evidencias=True)
        for rol_id in elegibles.values_list('rol_id', flat=True).distinct():
            asignaciones.get_or_create(rol_id=rol_id, permiso_id=nuevo.pk)


    nombre = 'Adjuntar evidencias a compromisos de otros responsables'
    adjuntar_global, _ = permiso.get_or_create(
        codigo='movil.adjuntar_global', defaults={'nombre': nombre, 'activo': True},
    )
    acceso_global = asignaciones.filter(
        activo=True, permiso__activo=True,
        permiso__codigo__in=('agenda.manage_all', 'agenda.manage'),
    ).values('rol_id')
    elegibles = asignaciones.filter(
        activo=True, permiso__activo=True,
        permiso__codigo='movil.subir_evidencias', rol_id__in=acceso_global,
    )
    for rol_id in elegibles.values_list('rol_id', flat=True):
        asignaciones.get_or_create(rol_id=rol_id, permiso_id=adjuntar_global.pk)


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0022_gestion_compromisos')]
    operations = [migrations.RunPython(migrar_permisos, migrations.RunPython.noop)]
