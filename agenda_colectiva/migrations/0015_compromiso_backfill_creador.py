from django.conf import settings
from django.db import migrations


def backfill_creador_desde_auditoria(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    Compromiso = apps.get_model('agenda_colectiva', 'Compromiso')
    RegistroAuditoria = apps.get_model('auditoriaApp', 'RegistroAuditoria')
    user_app, user_model = settings.AUTH_USER_MODEL.split('.')
    User = apps.get_model(user_app, user_model)

    for compromiso in Compromiso.objects.using(db_alias).filter(creado_por__isnull=True).iterator():
        nombre_evento = f'Creación Compromiso vecinal [{compromiso.pk}]'
        eventos = list(RegistroAuditoria.objects.using(db_alias).filter(evento=nombre_evento)[:2])
        if len(eventos) != 1:
            continue

        usuarios = list(User.objects.using(db_alias).filter(username=eventos[0].usuario)[:2])
        if len(usuarios) == 1:
            Compromiso.objects.using(db_alias).filter(pk=compromiso.pk).update(
                creado_por_id=usuarios[0].pk,
            )


class Migration(migrations.Migration):
    dependencies = [
        ('agenda_colectiva', '0014_compromiso_creado_por'),
        ('auditoriaApp', '0003_alerta_comentario'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(backfill_creador_desde_auditoria, migrations.RunPython.noop),
    ]