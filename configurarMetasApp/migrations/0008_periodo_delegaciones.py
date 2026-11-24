from django.db import migrations, models


def asignar_delegaciones_existentes(apps, schema_editor):
    Periodo = apps.get_model('configurarMetasApp', 'Periodo')
    Delegacion = apps.get_model('gestion_institucional', 'Delegacion')
    db_alias = schema_editor.connection.alias
    delegacion_ids = list(
        Delegacion.objects.using(db_alias).values_list('pk', flat=True)
    )
    asignaciones = {}

    for periodo in Periodo.objects.using(db_alias).all():
        ids = [periodo.delegacion_id] if periodo.delegacion_id else delegacion_ids
        if not ids and periodo.estado == 'Activo':
            raise RuntimeError(
                f'El período activo "{periodo.nombre}" no puede migrarse: no existen delegaciones.'
            )
        asignaciones[periodo.pk] = ids

    periodos_activos_por_delegacion = {}
    for periodo in Periodo.objects.using(db_alias).filter(estado='Activo'):
        for delegacion_id in asignaciones[periodo.pk]:
            periodos_activos_por_delegacion.setdefault(delegacion_id, []).append(periodo)

    conflictos = [
        (delegacion_id, periodos)
        for delegacion_id, periodos in periodos_activos_por_delegacion.items()
        if len(periodos) > 1
    ]
    if conflictos:
        detalles = '; '.join(
            f'delegación {delegacion_id}: {", ".join(p.nombre for p in periodos)}'
            for delegacion_id, periodos in conflictos
        )
        raise RuntimeError(
            'No se migraron los períodos porque hay varios activos para una delegación. '
            f'Resuelve estos conflictos y vuelve a ejecutar: {detalles}'
        )

    for periodo_id, ids in asignaciones.items():
        periodo = Periodo.objects.using(db_alias).get(pk=periodo_id)
        periodo.delegaciones.db_manager(db_alias).add(*ids)


def restaurar_delegacion_unica(apps, schema_editor):
    Periodo = apps.get_model('configurarMetasApp', 'Periodo')
    db_alias = schema_editor.connection.alias
    for periodo in Periodo.objects.using(db_alias).all():
        ids = list(periodo.delegaciones.using(db_alias).values_list('pk', flat=True))
        if len(ids) > 1:
            raise RuntimeError(
                f'No se puede revertir el período "{periodo.nombre}" con varias delegaciones.'
            )
        periodo.delegacion_id = ids[0] if ids else None
        periodo.save(using=db_alias, update_fields=['delegacion'])


class Migration(migrations.Migration):

    dependencies = [
        ('configurarMetasApp', '0007_periodo_cerrado_por_periodo_delegacion_and_more'),
        ('gestion_institucional', '0009_delegacion_delegado_alter_delegacion_encargado'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='periodo',
            name='periodo_activo_unico_por_delegacion',
        ),
        migrations.AddField(
            model_name='periodo',
            name='delegaciones',
            field=models.ManyToManyField(
                help_text='Delegaciones a las que se aplican este período y sus metas.',
                related_name='periodos',
                to='gestion_institucional.delegacion',
                verbose_name='Delegaciones',
            ),
        ),
        migrations.RunPython(asignar_delegaciones_existentes, restaurar_delegacion_unica),
        migrations.RemoveField(
            model_name='periodo',
            name='delegacion',
        ),
    ]