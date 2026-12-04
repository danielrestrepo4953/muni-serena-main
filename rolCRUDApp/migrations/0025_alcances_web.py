from django.db import migrations
from django.db.models import Q


def conservar_alcances(apps, schema_editor):
    alias = schema_editor.connection.alias
    permisos = apps.get_model('rolCRUDApp', 'permiso').objects.using(alias)
    roles = apps.get_model('rolCRUDApp', 'rol').objects.using(alias)
    asignaciones = apps.get_model('rolCRUDApp', 'RolPermiso').objects.using(alias)
    for codigo, nombre, filtro in (
        ('acceso.vision_global', 'Consultar todas las delegaciones', Q(tipo_rol='admin')),
        ('acceso.elegir_delegacion_vecinos', 'Elegir delegación de vecinos', Q(nombre='Coordinador')),
        ('social.editar_etapas_ajenas', 'Editar gestiones sociales de otros usuarios',
         Q(nombre__in=('Delegado', 'Coordinador'))),
    ):
        permiso, _ = permisos.get_or_create(codigo=codigo, defaults={'nombre': nombre, 'activo': True})
        for rol_id in roles.filter(filtro).values_list('pk', flat=True):
            asignaciones.get_or_create(rol_id=rol_id, permiso_id=permiso.pk)


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0024_funcion_institucional')]
    operations = [migrations.RunPython(conservar_alcances, migrations.RunPython.noop)]
