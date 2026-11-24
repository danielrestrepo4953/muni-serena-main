from django.db import migrations

CUENTAS_DEMO = (
    'superadmin',
    'test',
    'admin',
    'supervisor',
    'administrativo',
    'funcionario',
)


def desactivar_cuentas_demo(apps, schema_editor):
    """Desactiva las cuentas demo conocidas al desplegar.

    Solo toca correos @sgr.local para no afectar a personas reales que usen
    el mismo nombre de usuario. La operación es idempotente y reversible solo
    volviendo a activar las cuentas manualmente.
    """
    User = apps.get_model('auth', 'User')
    User.objects.using(schema_editor.connection.alias).filter(
        username__in=CUENTAS_DEMO,
        email__iendswith='@sgr.local',
    ).update(is_active=False)


class Migration(migrations.Migration):
    dependencies = [
        ('loginApp', '0010_alter_passkeycredential_credential_id'),
    ]

    operations = [
        migrations.RunPython(desactivar_cuentas_demo, migrations.RunPython.noop),
    ]
