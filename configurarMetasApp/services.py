from decimal import Decimal


def avance_item_meta(item):
    """Avance acumulado del ítem de meta.

    Suma: avance de desempeño + evidencias aceptadas.
    Las actividades aprobadas ya impactan el avance del desempeño.
    """
    from evidenciasApp.models import Evidencia

    total = Decimal('0')
    for desempeno in item.items_desempeno.filter(estado=True):
        total += Decimal(desempeno.avance or 0)
    total += item.evidencias.filter(estado=Evidencia.ESTADO_ACEPTADA).count()
    return float(total)


def porcentaje_cumplimiento_item(item):
    meta = float(item.meta or 0)
    if meta <= 0:
        return 0.0
    return round(avance_item_meta(item) / meta * 100, 2)


def resultado_ponderado_item(item, periodo=None):
    """Aporte ponderado del ítem al cumplimiento, con tope del período (%).."""
    periodo = periodo or item.periodo
    cumplimiento = porcentaje_cumplimiento_item(item)
    ponderado = cumplimiento * float(item.ponderacion or 0) / 100
    if periodo is not None and periodo.maximo_computable is not None:
        ponderado = min(ponderado, float(periodo.maximo_computable))
    return round(ponderado, 2)


def color_semaforo(cumplimiento, periodo, esperado_hoy=None):
    """Color y etiqueta del semáforo.

    Si se entrega la meta esperada al día, se aplica la regla de la guía:
    verde >= esperado; ámbar >= 60% del esperado; rojo < 60%.
    Si no, se conservan los umbrales absolutos configurables del período.
    """
    if esperado_hoy is not None:
        verde = float(esperado_hoy)
        ambar = verde * 0.6
    else:
        verde = float(getattr(periodo, 'semaforo_verde', None) or 80)
        ambar = float(getattr(periodo, 'semaforo_ambar', None) or 60)
    if cumplimiento >= verde:
        return 'success', 'VERDE'
    if cumplimiento >= ambar:
        return 'warning', 'ÁMBAR'
    return 'danger', 'ROJO'
