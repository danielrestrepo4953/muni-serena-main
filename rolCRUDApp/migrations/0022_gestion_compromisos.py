from django.db import migrations
from django.db.models import Q


def asignar_permisos(apps, schema_editor):
    alias = schema_editor.connection.alias
    Permiso = apps.get_model('rolCRUDApp', 'permiso')
    Rol = apps.get_model('rolCRUDApp', 'rol')
    RolPermiso = apps.get_model('rolCRUDApp', 'RolPermiso')
    for sufijo, nombre, filtro in (
        ('manage_own', 'Gestionar mis compromisos', Q(nombre='Funcionario')),
        ('manage_delegation', 'Gestionar compromisos de mi delegación', Q(nombre='Delegado')),
        ('manage_all', 'Gestionar todos los compromisos', Q(tipo_rol='admin') | Q(nombre='Coordinador')),
    ):
        permiso, _ = Permiso.objects.using(alias).get_or_create(
            codigo=f'agenda.{sufijo}', defaults={'nombre': nombre, 'descripcion': nombre, 'activo': True},
        )
        for rol in Rol.objects.using(alias).filter(filtro):
            RolPermiso.objects.using(alias).get_or_create(rol=rol, permiso=permiso)


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0021_actividades_verificar_periodo_cerrado')]
    operations = [migrations.RunPython(asignar_permisos, migrations.RunPython.noop)]
