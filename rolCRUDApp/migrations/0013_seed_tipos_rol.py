from django.db import migrations


TIPOS = [
    ('admin', 'Administrador', 'Acceso total al sistema (visión global de todas las delegaciones).'),
    ('user', 'Usuario', 'Acceso acotado según los permisos y la delegación asignada.'),
]


def crear_tipos(apps, schema_editor):
    TipoRol = apps.get_model('rolCRUDApp', 'TipoRol')
    for codigo, nombre, descripcion in TIPOS:
        TipoRol.objects.get_or_create(
            codigo=codigo,
            defaults={'nombre': nombre, 'descripcion': descripcion, 'activo': True},
        )


def borrar_tipos(apps, schema_editor):
    TipoRol = apps.get_model('rolCRUDApp', 'TipoRol')
    TipoRol.objects.filter(codigo__in=[codigo for codigo, _, _ in TIPOS]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ('rolCRUDApp', '0012_tiporol'),
    ]

    operations = [
        migrations.RunPython(crear_tipos, borrar_tipos),
    ]
