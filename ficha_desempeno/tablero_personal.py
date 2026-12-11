from pathlib import PurePosixPath

from django.db.models import F, Q, Value
from django.db.models.functions import Coalesce

from ActividadesApp.models import Actividad, EvidenciaActividad
from agenda_colectiva.models import Compromiso
from evidenciasApp.models import Evidencia
from loginApp.security import delegacion_de, periodo_medicion_activo

from .models import Funcionario


def contexto_tablero_personal(usuario):
    fichas = Funcionario.objects.filter(cuenta=usuario).select_related('delegacion').order_by('pk')
    principal = delegacion_de(usuario)
    funcionario = (fichas.filter(delegacion=principal).first() if principal else None) or fichas.first()
    periodo = periodo_medicion_activo(funcionario.delegacion) if funcionario else None
    return funcionario, periodo


def compromisos_del_tablero(usuario, funcionario, periodo):
    programacion = getattr(periodo, 'programacion', None)
    if programacion is None:
        return Compromiso.objects.none()
    return Compromiso.objects.filter(
        responsable=usuario, territorio_id=funcionario.delegacion_id, programacion=programacion,
    ).order_by('fecha_compromiso', 'pk')


def evidencias_del_tablero(usuario, funcionario, periodo):
    if periodo is None:
        return []
    delegacion_id = funcionario.delegacion_id
    programacion = getattr(periodo, 'programacion', None)
    directas = Evidencia.objects.filter(subido_por=usuario)
    if programacion is not None:
        directas = directas.filter(
            compromiso__programacion=programacion, compromiso__territorio_id=delegacion_id,
            compromiso__eliminado=False,
        )
        item_vigente = Q(item__programacion=programacion)
    else:
        directas = directas.filter(
            compromiso__isnull=True, item_meta__periodo=periodo, delegacion_id=delegacion_id,
        )
        item_vigente = Q(item__programacion__isnull=True, item__item_meta__periodo=periodo)
    directas = directas.order_by().values(
        'id', 'titulo', 'estado', 'subido_en', 'codigo',
        origen_registro=Value('compromiso'), registro_id=F('compromiso_id'),
    )

    actividades = Actividad.objects.alias(
        territorio_efectivo=Coalesce('delegacion_id', 'funcionario__delegacion_id'),
    ).filter(
        Q(compromiso__isnull=True) | Q(compromiso__eliminado=False),
        territorio_efectivo=delegacion_id,
    ).filter(item_vigente | Q(item__isnull=True, fecha__range=(periodo.fecha_inicio, periodo.fecha_fin)))
    adjuntos = EvidenciaActividad.objects.filter(
        subido_por=usuario, actividad__in=actividades,
    ).order_by().values(
        'id', 'archivo', estado=F('actividad__estado'), subido_en_fecha=F('subido_en'),
        codigo=F('actividad__codigo_evidencia'), origen_registro=Value('actividad'), registro_id=F('actividad_id'),
    )
    return directas.union(adjuntos, all=True).order_by('-subido_en', 'origen_registro', '-id')


def tarjeta_evidencia_personal(evidencia):
    origen = evidencia['origen_registro'] if evidencia['registro_id'] else 'evidencia'
    titulo = evidencia['titulo']
    if origen == 'actividad':
        titulo = PurePosixPath(titulo).name
    return {**evidencia, 'origen_registro': origen, 'titulo': titulo}
