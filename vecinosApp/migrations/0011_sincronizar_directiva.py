from django.db import migrations

CARGOS = (
    ('presidente_vecino', 'Presidente'),
    ('secretario', 'Secretario'),
    ('tesorero', 'Tesorero'),
)


def sincronizar(apps, schema_editor):
    JuntaVecinal = apps.get_model('vecinosApp', 'JuntaVecinal')
    MiembroDirectiva = apps.get_model('vecinosApp', 'MiembroDirectiva')

    for junta in JuntaVecinal.objects.all():
        for campo, cargo in CARGOS:
            vecino_id = getattr(junta, f'{campo}_id', None)
            if not vecino_id:
                continue
            if MiembroDirectiva.objects.filter(
                junta_id=junta.pk, vecino_id=vecino_id, activo=True,
            ).exists():
                continue
            if MiembroDirectiva.objects.filter(
                vecino_id=vecino_id, cargo=cargo, activo=True,
            ).exclude(junta_id=junta.pk).exists():
                continue
            MiembroDirectiva.objects.update_or_create(
                junta_id=junta.pk,
                cargo=cargo,
                defaults={'vecino_id': vecino_id, 'activo': True},
            )


def reverso(apps, schema_editor):
    MiembroDirectiva = apps.get_model('vecinosApp', 'MiembroDirectiva')
    MiembroDirectiva.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ('vecinosApp', '0010_miembrodirectiva'),
    ]

    operations = [
        migrations.RunPython(sincronizar, reverso),
    ]
