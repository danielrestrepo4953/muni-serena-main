# Generada manualmente: vuelve obligatorios telefono, delegacion y roles en el perfil.

import django.db.models.deletion
import sgr_project.fields
from django.db import migrations, models


def rellenar_telefonos_nulos(apps, schema_editor):
    usuario = apps.get_model('usuariosCRUDApp', 'usuario')
    usuario.objects.filter(telefono__isnull=True).update(telefono='')


class Migration(migrations.Migration):

    dependencies = [
        ('gestion_institucional', '0005_alter_delegacion_direccion_and_more'),
        ('usuariosCRUDApp', '0008_usuario_delegacion'),
    ]

    operations = [
        migrations.RunPython(rellenar_telefonos_nulos, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='usuario',
            name='telefono',
            field=sgr_project.fields.EncryptedCharField(max_length=255),
        ),
        migrations.AlterField(
            model_name='usuario',
            name='delegacion',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='gestion_institucional.delegacion', verbose_name='Delegación'),
        ),
        migrations.AlterField(
            model_name='usuario',
            name='roles',
            field=models.ForeignKey(on_delete=django.db.models.deletion.RESTRICT, to='rolCRUDApp.rol', verbose_name='Cargo'),
        ),
    ]
