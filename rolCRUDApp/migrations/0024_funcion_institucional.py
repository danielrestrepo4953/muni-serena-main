from django.db import migrations, models


def conservar_funciones(apps, schema_editor):
    roles = apps.get_model('rolCRUDApp', 'rol').objects.using(schema_editor.connection.alias)
    for nombre, funcion in (('Delegado', 'delegado'), ('Funcionario', 'salida_delegado')):
        rol_id = roles.filter(nombre__iexact=nombre).order_by('-estado', 'pk').values_list('pk', flat=True).first()
        if rol_id is not None:
            roles.filter(pk=rol_id).update(funcion_institucional=funcion)


class Migration(migrations.Migration):
    dependencies = [('rolCRUDApp', '0023_permisos_moviles')]
    operations = [
        migrations.AddField(
            model_name='rol',
            name='funcion_institucional',
            field=models.CharField(
                max_length=20, blank=True, null=True, unique=True,
                choices=[
                    ('delegado', 'Delegado de la delegación'),
                    ('salida_delegado', 'Rol al dejar el cargo de delegado'),
                ],
            ),
        ),
        migrations.RunPython(conservar_funciones, migrations.RunPython.noop),
    ]
