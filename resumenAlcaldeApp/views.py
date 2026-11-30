from django.db.models import Count, Q
from django.shortcuts import render

from agenda_colectiva.models import Compromiso
from atencion_social.models import AtencionCaso, CasoSocial
from atencionCiudadanaApp.models import AtencionCiudadana
from configurarMetasApp.models import Periodo, periodo_vigente
from gestorPeriodosApp.services import periodo_con_programacion
from evidenciasApp.models import Evidencia
from ficha_desempeno.models import Funcionario, RendimientoPeriodoSnapshot
from ficha_desempeno.views import _calcular_desempeno_comun
from gestion_institucional.models import Delegacion
from loginApp.security import delegacion_filtro
from rolCRUDApp.decorators import role_permission_required
from sgr_project.paginacion import paginar
from vecinosApp.models import JuntaVecinal, Vecino


def _conteo_por_delegacion(queryset, campo):
    """Cuenta registros por delegación: {delegacion_id: total}."""
    return {
        fila[campo]: fila['total']
        for fila in queryset.values(campo).annotate(total=Count('pk'))
    }


@role_permission_required('resumen.view')
def resumen_general(request):
    consulta = request.GET.get('q', '').strip()
    periodo_id = request.GET.get('periodo', '').strip()
    periodo_actual = (
        Periodo.objects.filter(pk=periodo_id).first()
        if periodo_id.isascii() and periodo_id.isdigit() and len(periodo_id) <= 18 else None
    )
    delegaciones = Delegacion.objects.filter(activo=True)
    delegacion = delegacion_filtro(request)
    if delegacion is not None:
        delegaciones = delegaciones.filter(pk=delegacion.pk)
    delegaciones = delegaciones.order_by('nombre')
    if consulta:
        delegaciones = delegaciones.filter(nombre__icontains=consulta)

    visibles = list(delegaciones)
    ids = [d.pk for d in visibles]

    atenciones = _conteo_por_delegacion(
        AtencionCiudadana.objects.filter(delegacion_id__in=ids), 'delegacion_id',
    )
    casos = _conteo_por_delegacion(
        CasoSocial.objects.filter(delegacion_id__in=ids), 'delegacion_id',
    )
    atenciones_caso = _conteo_por_delegacion(
        AtencionCaso.objects.filter(caso__delegacion_id__in=ids), 'caso__delegacion_id',
    )
    evidencias = _conteo_por_delegacion(
        Evidencia.objects.filter(delegacion_id__in=ids), 'delegacion_id',
    )
    evidencias_pendientes = _conteo_por_delegacion(
        Evidencia.objects.filter(delegacion_id__in=ids, estado=Evidencia.ESTADO_PENDIENTE),
        'delegacion_id',
    )
    compromisos_qs = Compromiso.objects.filter(territorio_id__in=ids)
    if periodo_actual is not None:
        compromisos_qs = compromisos_qs.filter(
            Q(programacion__periodo=periodo_actual)
            | Q(programacion__isnull=True, creado_en__date__range=(periodo_actual.fecha_inicio, periodo_actual.fecha_fin))
        )
    compromisos = _conteo_por_delegacion(compromisos_qs, 'territorio_id')
    compromisos_realizados = _conteo_por_delegacion(
        compromisos_qs.filter(estado=Compromiso.ESTADO_REALIZADO),
        'territorio_id',
    )
    vecinos = _conteo_por_delegacion(
        Vecino.objects.filter(territorio_id__in=ids), 'territorio_id',
    )
    juntas = _conteo_por_delegacion(
        JuntaVecinal.objects.filter(territorio_id__in=ids), 'territorio_id',
    )

    programaciones = {}
    snapshots = {}
    if periodo_actual:
        for programacion in periodo_actual.programaciones.filter(delegacion_id__in=ids).order_by('fecha_inicio', 'pk'):
            programaciones[programacion.delegacion_id] = programacion
        for snapshot in RendimientoPeriodoSnapshot.objects.filter(programacion__in=programaciones.values()):
            snapshots.setdefault(snapshot.programacion_id, []).append(
                (float(snapshot.cumplimiento_total), float(snapshot.semaforo_esperado or 0)),
            )

    funcionarios_por_delegacion = {}
    cumplimiento_por_delegacion = {}
    for funcionario in (
        Funcionario.objects.filter(delegacion_id__in=ids).prefetch_related('items')
    ):
        delegacion_id = funcionario.delegacion_id
        funcionarios_por_delegacion[delegacion_id] = funcionarios_por_delegacion.get(delegacion_id, 0) + 1
        seleccion = programaciones.get(delegacion_id)
        if periodo_actual and seleccion is None:
            continue
        if seleccion and seleccion.estado != seleccion.ESTADO_ACTIVO:
            continue
        desempeno = _calcular_desempeno_comun(
            funcionario,
            periodo_con_programacion(seleccion) if seleccion else periodo_vigente(delegacion=funcionario.delegacion),
        )
        cumplimiento_por_delegacion.setdefault(delegacion_id, []).append(
            (desempeno['cumplimiento'], desempeno['esperado_hoy']),
        )

    filas = []
    for delegacion in visibles:
        seleccion = programaciones.get(delegacion.pk)
        resultados = snapshots.get(seleccion.pk, []) if seleccion and seleccion.estado == seleccion.ESTADO_CERRADO else cumplimiento_por_delegacion.get(delegacion.pk, [])
        cumplimiento_promedio = (
            round(sum(resultado[0] for resultado in resultados) / len(resultados), 1)
            if resultados else 0.0
        )
        esperado_hoy = (
            sum(resultado[1] for resultado in resultados) / len(resultados)
            if resultados else 0.0
        )
        verde = esperado_hoy
        ambar = esperado_hoy * 0.6
        if cumplimiento_promedio >= verde:
            color = 'success'
        elif cumplimiento_promedio >= ambar:
            color = 'warning'
        else:
            color = 'danger'
        filas.append({
            'delegacion': delegacion,
            'atenciones': atenciones.get(delegacion.pk, 0),
            'casos': casos.get(delegacion.pk, 0),
            'atenciones_caso': atenciones_caso.get(delegacion.pk, 0),
            'evidencias': evidencias.get(delegacion.pk, 0),
            'evidencias_pendientes': evidencias_pendientes.get(delegacion.pk, 0),
            'compromisos': compromisos.get(delegacion.pk, 0),
            'compromisos_realizados': compromisos_realizados.get(delegacion.pk, 0),
            'vecinos': vecinos.get(delegacion.pk, 0),
            'juntas': juntas.get(delegacion.pk, 0),
            'funcionarios': funcionarios_por_delegacion.get(delegacion.pk, 0),
            'cumplimiento': cumplimiento_promedio,
            'color': color,
        })

    totales = {
        'atenciones': sum(atenciones.values()),
        'casos': sum(casos.values()),
        'evidencias': sum(evidencias.values()),
        'compromisos': sum(compromisos.values()),
        'vecinos': sum(vecinos.values()),
        'juntas': sum(juntas.values()),
    }
    kpis = [
        {'etiqueta': 'Delegaciones monitoreadas', 'valor': len(visibles), 'icono': 'bi-geo-alt'},
        {'etiqueta': 'Atenciones ciudadanas', 'valor': totales['atenciones'], 'icono': 'bi-pencil-square'},
        {'etiqueta': 'Casos sociales', 'valor': totales['casos'], 'icono': 'bi-people'},
        {'etiqueta': 'Evidencias', 'valor': totales['evidencias'], 'icono': 'bi-image'},
        {'etiqueta': 'Compromisos vecinales', 'valor': totales['compromisos'], 'icono': 'bi-kanban'},
        {'etiqueta': 'Vecinos registrados', 'valor': totales['vecinos'], 'icono': 'bi-person-lines-fill'},
        {'etiqueta': 'Juntas vecinales', 'valor': totales['juntas'], 'icono': 'bi-diagram-3'},
    ]

    page_obj, total = paginar(request, filas)
    return render(request, 'resumenAlcaldeApp/resumen.html', {
        'filas': page_obj.object_list,
        'page_obj': page_obj,
        'total': total,
        'kpis': kpis,
        'q': consulta,
        'periodos': Periodo.objects.order_by('-fecha_inicio'),
        'periodo_actual': periodo_actual,
        'periodo': periodo_actual or periodo_vigente(delegacion=delegacion),
    })
