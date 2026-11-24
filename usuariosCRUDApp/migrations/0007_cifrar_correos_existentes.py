from django.db import connection, migrations

from sgr_project.crypto import desencriptar, encriptar, esta_encriptado, indice_ciego


def cifrar_correos_existentes(apps, schema_editor):
    Usuario = apps.get_model('usuariosCRUDApp', 'usuario')
    tabla = Usuario._meta.db_table
    with connection.cursor() as cursor:
        # La tabla proviene de _meta, no de entrada del usuario.
        cursor.execute(f'SELECT id, correo FROM {tabla}')  # nosec B608
        filas = cursor.fetchall()
    for row_id, correo in filas:
        correo_plano = desencriptar(correo) if esta_encriptado(correo) else correo
        Usuario.objects.filter(pk=row_id).update(
            correo=correo if esta_encriptado(correo) else encriptar(correo),
            correo_hash=indice_ciego(correo_plano),
        )


class Migration(migrations.Migration):

    dependencies = [
        ('usuariosCRUDApp', '0006_usuario_correo_hash_alter_usuario_apellido_materno_and_more'),
    ]

    operations = [
        migrations.RunPython(cifrar_correos_existentes, migrations.RunPython.noop),
    ]
