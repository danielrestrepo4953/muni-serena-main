import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def migrar_responsable_a_cuenta(apps, schema_editor):
    """Mapea el responsable antiguo (Funcionario) a una cuenta de usuario por nombre.

    Los valores previos eran claves de `ficha_desempeno.Funcionario`, por lo que NO
    pueden reutilizarse como claves de usuario. Se intenta emparejar por nombre
    completo (first_name + last_name) y, si no, por username; si no hay cuenta
    equivalente, el responsable queda vacío.
    """
    Compromiso = apps.get_model('agenda_colectiva', 'Compromiso')
    User = apps.get_model(*settings.AUTH_USER_MODEL.split('.'))

    por_nombre = {}
    por_username = {}
    for usuario in User.objects.all():
        completo = f'{usuario.first_name} {usuario.last_name}'.strip().lower()
        if completo:
            por_nombre.setdefault(completo, usuario.pk)
        por_username.setdefault(usuario.username.lower(), usuario.pk)

    for compromiso in Compromiso.objects.select_related('responsable'):
        funcionario = compromiso.responsable
        if funcionario is None:
            continue
        nombre = (funcionario.nombre or '').strip().lower()
        cuenta_id = por_nombre.get(nombre) or por_username.get(nombre)
        if cuenta_id:
            Compromiso.objects.filter(pk=compromiso.pk).update(responsable_cuenta_id=cuenta_id)


class Migration(migrations.Migration):

    dependencies = [
        ('agenda_colectiva', '0003_alter_compromiso_vecino'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='compromiso',
            name='responsable_cuenta',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='compromisos_responsable',
                to=settings.AUTH_USER_MODEL,
                verbose_name='Usuario responsable',
            ),
        ),
        migrations.RunPython(migrar_responsable_a_cuenta, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name='compromiso',
            name='responsable',
        ),
        migrations.RenameField(
            model_name='compromiso',
            old_name='responsable_cuenta',
            new_name='responsable',
        ),
    ]
