from django.db import migrations, models
import django.db.models.deletion


def vincular_cargos(apps, schema_editor):
    Cargo = apps.get_model('catalogosApp', 'Cargo')
    Funcionario = apps.get_model('ficha_desempeno', 'Funcionario')
    nombres = (
        Funcionario.objects.exclude(cargo='')
        .values_list('cargo', flat=True)
        .distinct()
    )
    for nombre in nombres:
        if not nombre:
            continue
        cargo, _ = Cargo.objects.get_or_create(nombre=nombre.strip())
        Funcionario.objects.filter(cargo=nombre).update(cargo_ref=cargo)


class Migration(migrations.Migration):

    dependencies = [
        ('catalogosApp', '0006_cargo'),
        ('ficha_desempeno', '0012_actividad_avance_aplicado'),
    ]

    operations = [
        migrations.AddField(
            model_name='funcionario',
            name='cargo_ref',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name='funcionarios', to='catalogosApp.cargo',
                verbose_name='Cargo del catálogo',
            ),
        ),
        migrations.RunPython(vincular_cargos, migrations.RunPython.noop),
    ]
