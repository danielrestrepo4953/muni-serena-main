from django.db import migrations, models
from django.db.models import F
from django.utils import timezone


def convertir_revision_vigente(apps, schema_editor):
    Compromiso = apps.get_model('agenda_colectiva', 'Compromiso')
    Actividad = apps.get_model('ActividadesApp', 'Actividad')
    Programacion = apps.get_model('gestorPeriodosApp', 'ProgramacionPeriodo')
    alias = schema_editor.connection.alias
    hoy = timezone.localdate()
    vigentes = Programacion.objects.using(alias).filter(
        estado='Activo', inicio_real__lte=hoy, fecha_fin__gte=hoy,
    )
    periodos = dict(vigentes.values_list('pk', 'delegacion_id'))
    estados = {'Aprobada': 'Aceptada', 'Rechazada': 'Rechazada',
               'Correccion solicitada': 'Corrección solicitada'}
    compromisos = Compromiso.objects.using(alias).filter(revision_por_actividad=True, eliminado=False)
    for compromiso in compromisos.iterator():
        candidatas = list(Actividad.objects.using(alias).filter(
            compromiso_id=compromiso.pk, eliminado=False,
            descripcion__startswith=f'Compromiso {compromiso.pk}:',
        ).select_related('item', 'funcionario')[:2])
        if len(candidatas) != 1:
            continue
        actividad = candidatas[0]
        periodo_item = actividad.item.programacion_id if actividad.item_id else None
        periodo = compromiso.programacion_id or periodo_item
        if not periodo or periodos.get(periodo) != compromiso.territorio_id:
            continue
        if periodo_item and periodo_item != periodo:
            continue
        item_id = compromiso.item_id
        if not item_id and periodo_item == periodo and actividad.funcionario.cuenta_id == compromiso.responsable_id:
            if actividad.funcionario.delegacion_id == compromiso.territorio_id:
                item_id = actividad.item_id
        datos = {}
        if compromiso.revision == 'Pendiente':
            revision = estados.get(actividad.estado, 'Pendiente')
            if revision != 'Pendiente':
                datos.update(revision=revision, comentario_revision=actividad.observacion_verificacion,
                             verificador_id=actividad.verificador_id, verificado_en=actividad.verificado_en)
        compromisos.filter(pk=compromiso.pk).update(
            revision_por_actividad=False, actividad_revision_anterior_id=actividad.pk,
            programacion_id=periodo, item_id=item_id, version=F('version') + 1, **datos,
        )


class Migration(migrations.Migration):
    dependencies = [
        ('agenda_colectiva', '0020_compromiso_etapa_social'),
        ('ActividadesApp', '0008_alter_actividad_options_actividad_eliminado_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='compromiso',
            name='actividad_revision_anterior',
            field=models.OneToOneField(
                blank=True, null=True, editable=False, on_delete=models.PROTECT,
                related_name='compromiso_revision_directa', to='ActividadesApp.actividad',
            ),
        ),
        migrations.AddField(
            model_name='compromiso', name='avance_revision_convertida',
            field=models.BooleanField(default=False, editable=False),
        ),
        migrations.RunPython(convertir_revision_vigente, atomic=True),
    ]
