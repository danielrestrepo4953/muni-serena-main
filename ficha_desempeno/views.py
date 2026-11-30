from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, F, Max, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from agenda_colectiva.models import Compromiso
from auditoriaApp.services import registrar_evento
from configurarMetasApp.models import ItemMeta, Periodo, periodo_cerrado_en, periodo_vigente
from loginApp.security import filtrar_alcance_listado
from loginApp.security import (
    aplicar_filtro_delegacion, delegacion_activa_de, delegacion_filtro, periodo_medicion_activo,
)
from rolCRUDApp.decorators import (
    capability_required,
    role_permission_required,
    user_has_role_permission,
)
from sgr_project.busqueda import filtro_rut
from sgr_project.modal import eliminado_ok, es_peticion_ajax, guardado_ok, respuesta_formulario
from sgr_project.paginacion import paginar
from .forms import (
    ItemDesempenoForm,
    ReconocimientoForm,
    ReversionReconocimientoForm,
    SemaforoAjusteForm,
)
from .models import (
    Funcionario,
    ItemDesempeno,
    Reconocimiento,
    RendimientoPeriodoSnapshot,
    SemaforoAjuste,
)

DIAS_TRANSCURRIDOS = 46
DIAS_TOTALES = 91


def _items_funcionario_en_periodo(funcionario, periodo=None):
    items = funcionario.items.filter(estado=True)
    programacion = getattr(periodo, 'programacion', None) if periodo is not None else None
    if programacion is not None:
        return items.filter(programacion=programacion)
    if periodo is not None:
        return items.filter(Q(item_meta__periodo=periodo) | Q(item_meta__isnull=True))
    if funcionario.delegacion_id:
        from gestorPeriodosApp.models import ProgramacionPeriodo

        if ProgramacionPeriodo.objects.filter(delegacion_id=funcionario.delegacion_id).exists():
            return items.none()
    return items


def _cumplimiento_ponderado(funcionario, periodo=None):
    """Cumplimiento (%) ponderado por los ítems de desempeño, con tope del período."""
    periodo = periodo or periodo_vigente(delegacion=funcionario.delegacion)
    items = list(_items_funcionario_en_periodo(funcionario, periodo))
    if not items:
        if periodo is not None and getattr(periodo, 'programacion', None) is not None:
            acumulado = 0.0
        elif periodo is None and funcionario.delegacion_id:
            from gestorPeriodosApp.models import ProgramacionPeriodo

            if ProgramacionPeriodo.objects.filter(delegacion_id=funcionario.delegacion_id).exists():
                acumulado = 0.0
            else:
                acumulado = (
                    (funcionario.avance_actual / funcionario.meta_trimestre) * 100
                    if funcionario.meta_trimestre else 0.0
                )
        else:
            acumulado = (
                (funcionario.avance_actual / funcionario.meta_trimestre) * 100
                if funcionario.meta_trimestre else 0.0
            )
    else:
        total_ponderador = sum(float(item.ponderador) for item in items) or 100.0
        acumulado = 0.0
        for item in items:
            avance_item = (float(item.avance) / float(item.meta) * 100) if item.meta else 0.0
            acumulado += avance_item * (float(item.ponderador) / total_ponderador)

    if periodo is not None:
        reconocimientos = _reconocimientos_en_periodo(funcionario, periodo).filter(
            revertido_en__isnull=True,
        )
        from .services import reconocimientos_con_efecto_en_puntaje

        acumulado += sum(float(r.valor or 0) for r in reconocimientos_con_efecto_en_puntaje(
            reconocimientos, periodo,
        ))
        acumulado = max(0.0, min(acumulado, float(periodo.maximo_computable)))
    return acumulado


def _ids_reconocimientos_sin_puntaje(funcionario, periodo):
    if periodo is None:
        return set()
    from .services import reconocimientos_con_efecto_en_puntaje

    ajustes = list(_reconocimientos_en_periodo(funcionario, periodo).filter(revertido_en__isnull=True))
    aplicados = reconocimientos_con_efecto_en_puntaje(ajustes, periodo)
    return {ajuste.pk for ajuste in ajustes} - {ajuste.pk for ajuste in aplicados}


def _reconocimientos_en_periodo(funcionario, periodo):
    reconocimientos = funcionario.reconocimientos.all()
    if periodo is None:
        return reconocimientos.none()

    programacion = getattr(periodo, 'programacion', None)
    legado = Q(periodo__isnull=True)
    if periodo.fecha_inicio and periodo.fecha_fin:
        legado &= Q(fecha__range=(periodo.fecha_inicio, periodo.fecha_fin))
    else:
        legado &= Q(pk__in=[])

    if programacion is not None:
        return reconocimientos.filter(
            Q(programacion=programacion)
            | Q(programacion__isnull=True, periodo=periodo)
            | legado,
        )
    return reconocimientos.filter(Q(periodo=periodo) | legado)


def _periodo_abierto(periodo):
    hoy = timezone.localdate()
    return bool(
        periodo is not None
        and periodo.estado == Periodo.ESTADO_ACTIVO
        and periodo.fecha_inicio is not None
        and periodo.fecha_fin is not None
        and periodo.fecha_inicio <= hoy <= periodo.fecha_fin
    )


def _bloquear_periodo_vigente(funcionario):
    periodo = periodo_vigente(delegacion=funcionario.delegacion)
    if not _periodo_abierto(periodo):
        return None

    programacion = getattr(periodo, 'programacion', None)
    if programacion is not None:
        from gestorPeriodosApp.models import ProgramacionPeriodo

        ProgramacionPeriodo.objects.select_for_update().get(pk=programacion.pk)
    else:
        Periodo.objects.select_for_update().get(pk=periodo.pk)

    actual = periodo_vigente(delegacion=funcionario.delegacion)
    if not _periodo_abierto(actual):
        return None
    programacion_actual = getattr(actual, 'programacion', None)
    if actual.pk != periodo.pk or getattr(programacion_actual, 'pk', None) != getattr(programacion, 'pk', None):
        return None
    return actual


def _calcular_desempeno_comun(funcionario, periodo=None):
    periodo = periodo if periodo is not None else periodo_vigente(delegacion=funcionario.delegacion)

    if periodo is not None and periodo.dias_totales:
        dias_totales_base = periodo.dias_totales
        ajuste = None
        if funcionario.pk:
            ajuste = funcionario.ajustes_semaforo.filter(periodo=periodo).first()
        ausencias = ajuste.total_ausencias if ajuste else 0
        dias_totales = max(1, dias_totales_base - ausencias)
        dias_transcurridos = min(periodo.dias_transcurridos or 0, dias_totales)
    else:
        dias_totales_base = DIAS_TOTALES
        ausencias = 0
        dias_totales = DIAS_TOTALES
        dias_transcurridos = DIAS_TRANSCURRIDOS

    meta_esperada_hoy = (dias_transcurridos / dias_totales) * 100 if dias_totales else 0
    pct_cumplimiento = _cumplimiento_ponderado(funcionario, periodo)

    from configurarMetasApp.services import color_semaforo

    color, etiqueta = color_semaforo(pct_cumplimiento, periodo, esperado_hoy=meta_esperada_hoy)
    color_label = {
        'VERDE': 'VERDE (Cumpliendo Meta)',
        'ÁMBAR': 'ÁMBAR (Alerta Desviación)',
        'ROJO': 'ROJO (Insuficiente)',
    }[etiqueta]

    return {
        'cumplimiento': round(pct_cumplimiento, 2),
        'esperado_hoy': round(meta_esperada_hoy, 2),
        'color': color,
        'color_label': color_label,
        'dias_transcurridos': dias_transcurridos,
        'dias_totales': dias_totales,
        'dias_totales_base': dias_totales_base,
        'ausencias': ausencias,
        'dias_restantes': periodo.dias_restantes if periodo else None,
        'periodo': periodo,
    }


def _roles_de(funcionario):
    """Nombres de los roles de la cuenta vinculada al funcionario."""
    if not funcionario.cuenta_id:
        return []
    return list(
        funcionario.cuenta.asignaciones_roles.filter(rol__estado=True)
        .values_list('rol__nombre', flat=True)
    )


def _content_type_funcionario_id():
    from django.contrib.contenttypes.models import ContentType

    return ContentType.objects.get_for_model(Funcionario).pk


def _normalizar_ponderadores_item(item, periodo_anterior=None):
    from .services import normalizar_ponderadores_periodo, normalizar_ponderadores_programacion

    if item.programacion_id:
        return normalizar_ponderadores_programacion(
            item.programacion,
            funcionario_id=item.funcionario_id,
        )

    periodos = {}
    if periodo_anterior is not None:
        periodos[periodo_anterior.pk] = periodo_anterior
    if item.item_meta_id:
        periodo_actual = item.item_meta.periodo
        periodos[periodo_actual.pk] = periodo_actual
    return sum(
        normalizar_ponderadores_periodo(periodo, funcionario_id=item.funcionario_id)
        for periodo in periodos.values()
    )


def _comentarios_de(funcionario):
    from django.contrib.contenttypes.models import ContentType

    from auditoriaApp.models import Comentario

    ct = ContentType.objects.get_for_model(Funcionario)
    return Comentario.objects.filter(content_type=ct, object_id=funcionario.pk).select_related('autor')


@role_permission_required('desempeno.view')
def vista_ficha_personal_lista(request):
    consulta = request.GET.get('q', '').strip()
    funcionarios = aplicar_filtro_delegacion(
        request,
        Funcionario.objects.select_related('delegacion', 'cuenta', 'cuenta__security_profile').all(),
        'delegacion',
    )
    funcionarios = filtrar_alcance_listado(request, funcionarios)
    if consulta:
        funcionarios = funcionarios.filter(
            Q(nombre__icontains=consulta)
            | Q(cargo__icontains=consulta)
            | Q(delegacion__nombre__icontains=consulta)
            | Q(cuenta__username__icontains=consulta)
            | Q(cuenta__first_name__icontains=consulta)
            | Q(cuenta__last_name__icontains=consulta)
            | Q(cuenta__security_profile__codigo_funcionario__icontains=consulta)
            | filtro_rut(consulta, 'cuenta__security_profile__rut_hash')
        )

    acumulado = {}
    for funcionario in funcionarios:
        desempeno = _calcular_desempeno_comun(funcionario)
        clave = funcionario.delegacion.nombre if funcionario.delegacion_id else 'Sin delegación'
        fila = acumulado.setdefault(clave, {'suma': 0.0, 'cantidad': 0})
        fila['suma'] += desempeno['cumplimiento']
        fila['cantidad'] += 1
    por_delegacion = [
        {'nombre': clave, 'promedio': round(datos['suma'] / datos['cantidad'], 2), 'cantidad': datos['cantidad']}
        for clave, datos in sorted(acumulado.items())
    ]

    page_obj, total = paginar(request, funcionarios)
    filas = list(page_obj.object_list)
    for funcionario in filas:
        desempeno = _calcular_desempeno_comun(funcionario)
        funcionario.cumplimiento = desempeno['cumplimiento']
        funcionario.color = desempeno['color']
        funcionario.roles = ', '.join(_roles_de(funcionario))

    return render(request, 'ficha_desempeno/ficha_personal_lista.html', {
        'funcionarios': filas,
        'page_obj': page_obj,
        'total': total,
        'q': consulta,
        'por_delegacion': por_delegacion,
    })


@role_permission_required('desempeno.edit')
def editar_semaforo(request, funcionario_id):
    funcionario = get_object_or_404(_fichas_visibles(request), pk=funcionario_id)
    periodo = periodo_vigente(delegacion=funcionario.delegacion)
    if periodo is None:
        messages.error(request, 'No hay un período vigente para ajustar el semáforo.')
        return redirect('ficha_personal_detalle', funcionario_id=funcionario.pk)

    ajuste, _ = SemaforoAjuste.objects.get_or_create(
        funcionario=funcionario,
        periodo=periodo,
    )
    form = SemaforoAjusteForm(request.POST or None, instance=ajuste)
    if request.method == 'POST' and form.is_valid():
        form.save()
        registrar_evento(
            'Ajuste de semáforo actualizado', request=request,
            identificador_objetivo=str(funcionario.pk),
        )
        messages.success(request, 'Ajuste de semáforo actualizado correctamente.')
        return guardado_ok(
            request, reverse('ficha_personal_detalle', kwargs={'funcionario_id': funcionario.pk}),
        )

    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form,
            'form_action': request.path,
            'button_label': 'Guardar ajuste',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Ajustar semáforo de {funcionario.nombre}',
        'description': 'Registra licencias, vacaciones, emergencias y compensatorios para ajustar los días computables.',
        'button_label': 'Guardar ajuste',
        'secondary_url': 'ficha_personal_detalle',
        'secondary_url_args': [funcionario.pk],
        'secondary_label': 'Volver a la ficha',
    })


@role_permission_required('desempeno.view')
def vista_ficha_personal(request, funcionario_id):
    funcionario = (
        aplicar_filtro_delegacion(
            request,
            Funcionario.objects.select_related('delegacion', 'cuenta').prefetch_related('items'),
            'delegacion',
        )
        .filter(pk=funcionario_id)
        .first()
    )
    if funcionario is None:
        messages.error(request, 'Funcionario no encontrado.')
        return redirect('ficha_personal_lista')

    periodo = periodo_vigente(delegacion=funcionario.delegacion)
    funcionario.items_vigentes = _items_funcionario_en_periodo(funcionario, periodo)
    sin_metas_pendientes = bool(
        periodo is not None
        and getattr(periodo, 'programacion', None) is not None
        and not funcionario.items_vigentes.exists()
    )
    desempeno = _calcular_desempeno_comun(funcionario, periodo)

    cuenta = funcionario.cuenta
    ultimo_ingreso = cuenta.last_login if cuenta else None
    dias_sin_ingresar = (timezone.now() - ultimo_ingreso).days if ultimo_ingreso else None
    metricas_registros = _metricas_registros_funcionario(funcionario)

    context = {
        'funcionario': funcionario,
        'periodo': periodo,
        'tiene_historial_periodos': RendimientoPeriodoSnapshot.objects.filter(
            funcionario=funcionario,
        ).exists(),
        'sin_metas_pendientes': sin_metas_pendientes,
        'cumplimiento': desempeno['cumplimiento'],
        'esperado_hoy': desempeno['esperado_hoy'],
        'color': desempeno['color'],
        'color_label': desempeno['color_label'],
        'dias_transcurridos': desempeno['dias_transcurridos'],
        'dias_totales': desempeno['dias_totales'],
        'dias_totales_base': desempeno['dias_totales_base'],
        'ausencias': desempeno['ausencias'],
        'roles_cuenta': _roles_de(funcionario),
        'reconocimientos_sin_puntaje': _ids_reconocimientos_sin_puntaje(funcionario, periodo),
        'reconocimientos': funcionario.reconocimientos.select_related(
            'registrado_por', 'revertido_por', 'periodo', 'programacion__periodo',
        ),
        'puede_ajustar_desempeno': user_has_role_permission(request.user, 'desempeno.adjust'),
        'reconocimientos_revertibles': (
            set(
                _reconocimientos_en_periodo(funcionario, periodo)
                .filter(periodo=periodo, revertido_en__isnull=True)
                .values_list('pk', flat=True)
            )
            if _periodo_abierto(periodo) else set()
        ),
        'periodo_abierto': _periodo_abierto(periodo),
        'ultimo_ingreso': ultimo_ingreso,
        'dias_sin_ingresar': dias_sin_ingresar,
        **metricas_registros,
        'comentarios': _comentarios_de(funcionario),
        'content_type_id': _content_type_funcionario_id(),
    }
    return render(request, 'ficha_desempeno/ficha_personal.html', context)


def _fichas_visibles(request):
    """Fichas de desempeño que el usuario puede ver según su delegación."""
    return aplicar_filtro_delegacion(
        request,
        Funcionario.objects.select_related('delegacion', 'cuenta', 'cuenta__security_profile'),
        'delegacion',
    )


def _metricas_registros_funcionario(funcionario):
    cuenta = funcionario.cuenta
    if cuenta is None:
        return {
            'total_registros': 0,
            'fecha_ultimo_registro': None,
            'dias_desde_ultimo_registro': None,
            'promedio_diario': None,
        }

    from ActividadesApp.models import Actividad
    from agenda_colectiva.models import Compromiso
    from atencion_social.models import AtencionCaso

    fuentes = (
        Actividad.objects.filter(funcionario=funcionario, cuenta_id=cuenta.pk),
        Compromiso.objects.filter(creado_por_id=cuenta.pk),
        AtencionCaso.objects.filter(registrado_por_id=cuenta.pk),
    )
    total = 0
    fechas_ultimo_registro = []
    for registros in fuentes:
        agregado = registros.aggregate(total=Count('pk'), ultimo=Max('creado_en'))
        total += agregado['total'] or 0
        if agregado['ultimo'] is not None:
            fechas_ultimo_registro.append(agregado['ultimo'])

    ultimo_registro = max(fechas_ultimo_registro) if fechas_ultimo_registro else None
    hoy = timezone.localdate()
    dias_desde_ultimo_registro = (
        (hoy - timezone.localtime(ultimo_registro).date()).days
        if ultimo_registro is not None else None
    )
    fecha_creacion_cuenta = timezone.localtime(cuenta.date_joined).date()
    dias_desde_creacion = max(1, (hoy - fecha_creacion_cuenta).days + 1)

    return {
        'total_registros': total,
        'fecha_ultimo_registro': ultimo_registro,
        'dias_desde_ultimo_registro': dias_desde_ultimo_registro,
        'promedio_diario': round(total / dias_desde_creacion, 2),
    }


@role_permission_required('desempeno.view')
def vista_historial_periodos(request, funcionario_id):
    funcionario = get_object_or_404(_fichas_visibles(request), pk=funcionario_id)
    snapshots = RendimientoPeriodoSnapshot.objects.filter(
        funcionario=funcionario,
    ).prefetch_related('items', 'ajustes').order_by('-fecha_cierre', '-pk')
    snapshot_id = request.GET.get('periodo', '')
    snapshot = snapshots.filter(pk=snapshot_id).first() if snapshot_id.isdigit() else None
    snapshot = snapshot or snapshots.first()
    return render(request, 'ficha_desempeno/historial_periodos.html', {
        'funcionario': funcionario,
        'snapshots': snapshots,
        'snapshot': snapshot,
        'desde_tablero_personal': False,
    })


@role_permission_required('desempeno.view')
def vista_mi_historial_periodos(request):
    funcionario = Funcionario.objects.select_related('delegacion', 'cargo_ref').filter(
        cuenta=request.user,
    ).first()
    snapshots = RendimientoPeriodoSnapshot.objects.none()
    if funcionario is not None:
        snapshots = RendimientoPeriodoSnapshot.objects.filter(
            funcionario=funcionario,
        ).prefetch_related(
            'items', 'ajustes', 'compromisos', 'evidencias',
        ).order_by('-fecha_cierre', '-pk')
    snapshot_id = request.GET.get('periodo', '')
    snapshot = snapshots.filter(pk=snapshot_id).first() if snapshot_id.isdigit() else None
    snapshot = snapshot or snapshots.first()
    return render(request, 'ficha_desempeno/historial_periodos.html', {
        'funcionario': funcionario,
        'snapshots': snapshots,
        'snapshot': snapshot,
        'desde_tablero_personal': True,
    })


def _items_visibles(request):
    """Ítems de desempeño visibles según la delegación de su funcionario."""
    return aplicar_filtro_delegacion(
        request,
        ItemDesempeno.objects.filter(estado=True).select_related(
            'funcionario', 'funcionario__delegacion',
        ),
        'funcionario__delegacion',
    )


@role_permission_required('desempeno.create')
def crear_item_desempeno(request, funcionario_id):
    funcionario = get_object_or_404(_fichas_visibles(request), pk=funcionario_id)
    form = ItemDesempenoForm(request.POST or None, funcionario=funcionario)
    if request.method == 'POST' and form.is_valid():
        item = form.save(commit=False)
        item.funcionario = funcionario
        try:
            with transaction.atomic():
                item.save()
                _normalizar_ponderadores_item(item)
        except ValidationError as error:
            form.add_error('ponderador', error)
        else:
            registrar_evento(
                'Ítem de desempeño creado', request=request, identificador_objetivo=str(item.pk),
            )
            messages.success(request, 'Ítem de desempeño agregado correctamente.')
            return guardado_ok(request, reverse('ficha_personal_detalle', kwargs={'funcionario_id': funcionario.pk}))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Agregar ítem',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Agregar ítem a {funcionario.nombre}',
        'description': 'Define el ítem de medición y su meta para la evaluación de desempeño.',
        'button_label': 'Agregar ítem',
        'secondary_url': 'ficha_personal_detalle',
        'secondary_url_args': [funcionario.pk],
        'secondary_label': 'Volver a la ficha',
    })


@role_permission_required('desempeno.edit')
def editar_item_desempeno(request, funcionario_id, item_id):
    item = get_object_or_404(_items_visibles(request), pk=item_id, funcionario_id=funcionario_id)
    funcionario = item.funcionario
    periodo_anterior = item.item_meta.periodo if item.item_meta_id else None
    form = ItemDesempenoForm(request.POST or None, instance=item, funcionario=funcionario)
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                item = form.save()
                _normalizar_ponderadores_item(item, periodo_anterior=periodo_anterior)
        except ValidationError as error:
            form.add_error('ponderador', error)
        else:
            registrar_evento(
                'Ítem de desempeño actualizado', request=request, identificador_objetivo=str(item.pk),
            )
            messages.success(request, 'Ítem de desempeño actualizado correctamente.')
            return guardado_ok(request, reverse('ficha_personal_detalle', kwargs={'funcionario_id': funcionario_id}))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Guardar cambios',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Editar ítem: {item.nombre}',
        'description': 'Actualiza el avance, la meta o el ponderador del ítem.',
        'button_label': 'Guardar cambios',
        'secondary_url': 'ficha_personal_detalle',
        'secondary_url_args': [funcionario_id],
        'secondary_label': 'Volver a la ficha',
    })


@role_permission_required('desempeno.delete')
@require_POST
def eliminar_item_desempeno(request, funcionario_id, item_id):
    item = get_object_or_404(_items_visibles(request), pk=item_id, funcionario_id=funcionario_id)
    with transaction.atomic():
        funcionario = item.funcionario
        programacion = item.programacion
        periodo = item.item_meta.periodo if item.item_meta_id else None
        item.delete(user=request.user)
        registrar_evento('Ítem de desempeño eliminado (recuperable)', request=request, identificador_objetivo=str(item.pk))
        if programacion is not None:
            from .services import normalizar_ponderadores_programacion

            normalizar_ponderadores_programacion(programacion, funcionario_id=funcionario.pk)
        elif periodo is not None:
            from .services import normalizar_ponderadores_periodo

            normalizar_ponderadores_periodo(periodo, funcionario_id=funcionario.pk)
    messages.warning(request, 'El ítem de desempeño fue eliminado.')
    return eliminado_ok(request, reverse('ficha_personal_detalle', args=[funcionario_id]), 'El ítem de desempeño fue eliminado.')


@role_permission_required('desempeno.edit')
def vista_registrar_actividad(request, funcionario_id):
    """Compatibilidad: el registro de actividades vive ahora en ActividadesApp."""
    messages.info(request, 'El registro de actividades se trasladó al módulo Actividades.')
    return redirect('actividades_app_crear')


# --- Compatibilidad con el módulo legacy de actividades ---

@role_permission_required('actividades.view')
def actividades_lista(request):
    from ActividadesApp.views import actividades_lista as nueva_lista
    return nueva_lista(request)


@role_permission_required('actividades.create')
def crear_actividad(request):
    messages.info(request, 'Usa el módulo Actividades para registrar gestiones con evidencias.')
    return redirect('actividades_app_crear')


@role_permission_required('actividades.edit')
def editar_actividad(request, actividad_id):
    messages.info(request, 'La edición de actividades se realiza en el módulo Actividades.')
    return redirect('actividades_app_lista')


@role_permission_required('actividades.delete')
@require_POST
def eliminar_actividad(request, actividad_id):
    messages.info(request, 'La gestión de actividades se realiza en el módulo Actividades.')
    return redirect('actividades_app_lista')


@capability_required('valida_evidencias')
@role_permission_required('actividades.view')
@require_POST
def verificar_actividad(request, actividad_id):
    messages.info(request, 'La verificación de actividades se realiza en el módulo Actividades.')
    return redirect('actividades_app_lista')


# --- Tableros (RF-028, RF-029, RF-031) y resumen de rezago ---

@role_permission_required('desempeno.view')
def vista_mi_tablero(request):
    """Tablero personal: metas, avance diario, semáforo, compromisos y evidencias del funcionario."""
    from evidenciasApp.models import Evidencia

    funcionario = (
        aplicar_filtro_delegacion(
            request,
            Funcionario.objects.select_related('delegacion', 'cuenta').prefetch_related('items__item_meta'),
            'delegacion',
        )
        .filter(cuenta=request.user)
        .first()
    )
    periodo = periodo_vigente(delegacion=funcionario.delegacion) if funcionario else None
    compromisos_page, compromisos_total = paginar(
        request, Compromiso.objects.filter(responsable=request.user).order_by('fecha_compromiso'),
    )
    compromisos_pagina = compromisos_page.object_list
    return render(request, 'ficha_desempeno/tablero_personal.html', {
        **_resumen_personal(funcionario, periodo),
        'tiene_historial_periodos': bool(
            funcionario
            and RendimientoPeriodoSnapshot.objects.filter(funcionario=funcionario).exists()
        ),
        'compromisos': compromisos_pagina,
        'page_obj': compromisos_page,
        'total': compromisos_total,
        'evidencias': Evidencia.objects.filter(subido_por=request.user).order_by('-subido_en')[:10],
    })


def _resumen_personal(funcionario, periodo):
    if funcionario:
        funcionario.items_vigentes = _items_funcionario_en_periodo(funcionario, periodo)
    return {
        'funcionario': funcionario,
        'periodo': periodo,
        'desempeno': _calcular_desempeno_comun(funcionario, periodo) if funcionario else None,
        'sin_metas_pendientes': bool(
            funcionario
            and getattr(periodo, 'programacion', None) is not None
            and not funcionario.items_vigentes.exists()
        ),
    }


@never_cache
@login_required
@require_GET
def modal_periodo_actual(request):
    perfil = getattr(request.user, 'security_profile', None)
    if not perfil or not perfil.correo_verificado:
        raise Http404
    delegacion = delegacion_activa_de(request)
    periodo = periodo_medicion_activo(delegacion)
    if periodo is None:
        raise Http404

    puede_ver_desempeno = user_has_role_permission(request.user, 'desempeno.view')
    contexto = {
        'delegacion': delegacion,
        'periodo': periodo,
        'puede_ver_desempeno': puede_ver_desempeno,
    }
    if puede_ver_desempeno:
        funcionario = Funcionario.objects.filter(cuenta=request.user, delegacion=delegacion).first()
        filas, _ = _filas_desempeno(request, periodo, delegacion=delegacion)
        contexto.update(_indicadores_delegacion(filas))
        contexto.update(_resumen_personal(funcionario, periodo))
    return render(request, 'ficha_desempeno/modal_periodo_actual.html', contexto)


def _filas_desempeno(request, periodo, consulta='', *, delegacion=None):
    umbral = float(periodo.umbral_minimo_cumplimiento) if periodo else 80
    funcionarios = aplicar_filtro_delegacion(
        request, Funcionario.objects.select_related('delegacion', 'cuenta'), 'delegacion',
    )
    if delegacion is not None:
        funcionarios = funcionarios.filter(delegacion=delegacion)
    elif periodo is not None:
        funcionarios = funcionarios.filter(delegacion__periodos=periodo).distinct()
    if consulta:
        funcionarios = funcionarios.filter(
            Q(nombre__icontains=consulta)
            | Q(cargo__icontains=consulta)
            | Q(cuenta__username__icontains=consulta)
            | Q(cuenta__first_name__icontains=consulta)
            | Q(cuenta__last_name__icontains=consulta)
            | filtro_rut(consulta, 'cuenta__security_profile__rut_hash')
        )
    filas = []
    for funcionario in funcionarios:
        periodo_funcionario = (
            periodo if delegacion is not None else periodo_vigente(delegacion=funcionario.delegacion)
        )
        if periodo is not None and (
            periodo_funcionario is None or periodo_funcionario.pk != periodo.pk
        ):
            continue
        desempeno = _calcular_desempeno_comun(funcionario, periodo_funcionario)
        umbral_funcionario = (
            float(desempeno['periodo'].umbral_minimo_cumplimiento)
            if desempeno['periodo'] else 80
        )
        roles_lista = _roles_de(funcionario)
        filas.append({
            'funcionario': funcionario,
            'periodo': desempeno['periodo'],
            'cumplimiento': desempeno['cumplimiento'],
            'color': desempeno['color'],
            'color_label': desempeno['color_label'],
            'esperado_hoy': desempeno['esperado_hoy'],
            'roles': ', '.join(roles_lista),
            'roles_lista': roles_lista,
            'umbral': umbral_funcionario,
            'es_rezago': desempeno['cumplimiento'] < umbral_funcionario,
            'tiene_items': _items_funcionario_en_periodo(
                funcionario, desempeno['periodo'],
            ).exists(),
        })
    return filas, umbral


def _coincide_busqueda_funcionario(fila, consulta):
    consulta = consulta.casefold()
    funcionario = fila['funcionario']
    valores = [funcionario.nombre, funcionario.cargo]
    if funcionario.cuenta_id:
        valores.extend((
            funcionario.cuenta.username,
            funcionario.cuenta.first_name,
            funcionario.cuenta.last_name,
        ))
    return any(consulta in (valor or '').casefold() for valor in valores)


def _indicadores_delegacion(filas):
    elegibles = [
        fila for fila in filas if _periodo_abierto(fila['periodo']) and fila['tiene_items']
    ]
    total = len(elegibles)
    return {
        'promedio_avance_diario': (
            round(sum(fila['esperado_hoy'] for fila in elegibles) / total, 2) if total else None
        ),
        'cumplimiento_total_delegacion': (
            round(sum(fila['cumplimiento'] for fila in elegibles) / total, 2) if total else None
        ),
        'funcionarios_indicadores': total,
    }


@role_permission_required('desempeno.view')
def vista_tablero_delegacion(request):
    """Tablero de la delegación activa con resumen de rezago (RF-029, punto 53)."""
    delegacion = delegacion_activa_de(request) or delegacion_filtro(request)
    periodo = periodo_medicion_activo(delegacion)
    consulta = request.GET.get('q', '').strip()
    todas_filas, umbral = _filas_desempeno(request, periodo, delegacion=delegacion) if delegacion else ([], None)
    filas_filtradas = (
        [fila for fila in todas_filas if _coincide_busqueda_funcionario(fila, consulta)]
        if consulta else todas_filas
    )
    rezago_todas = [fila for fila in filas_filtradas if periodo and fila['es_rezago']]
    pagina_rezago, total_rezago = paginar(
        request, rezago_todas,
        parametro='page_rezago',
        parametro_por_pagina='per_page_rezago',
    )
    pagina_funcionarios, total_funcionarios = paginar(
        request, filas_filtradas,
        parametro='page_funcionarios',
        parametro_por_pagina='per_page_funcionarios',
    )
    parametros_rezago = request.GET.copy()
    if request.GET.get('panel_rezago') == '1':
        parametros_rezago.pop('panel_rezago', None)
    else:
        parametros_rezago['panel_rezago'] = '1'
    parametros_funcionarios = request.GET.copy()
    if request.GET.get('panel_funcionarios') == '1':
        parametros_funcionarios.pop('panel_funcionarios', None)
    else:
        parametros_funcionarios['panel_funcionarios'] = '1'
    return render(request, 'ficha_desempeno/tablero_delegacion.html', {
        'filas': pagina_funcionarios.object_list,
        'rezago': pagina_rezago.object_list,
        'page_obj_funcionarios': pagina_funcionarios,
        'page_obj_rezago': pagina_rezago,
        'periodo': periodo,
        'delegacion': delegacion,
        'umbral': umbral,
        'total': total_funcionarios,
        'total_funcionarios': total_funcionarios,
        'total_rezago': total_rezago,
        'q': consulta,
        **_indicadores_delegacion(todas_filas),
        'rezago_abierto': request.GET.get('panel_rezago') == '1',
        'funcionarios_abierto': request.GET.get('panel_funcionarios') == '1',
        'url_toggle_rezago': f'?{parametros_rezago.urlencode()}',
        'url_toggle_funcionarios': f'?{parametros_funcionarios.urlencode()}',
    })


@role_permission_required('desempeno.view')
def vista_global(request):
    """Vista global calculada con el período general activo."""
    from rolCRUDApp.models import rol as Rol
    from gestorPeriodosApp.models import ProgramacionPeriodo

    funcionarios_visibles = aplicar_filtro_delegacion(
        request, Funcionario.objects.all(), 'delegacion',
    )
    delegacion_ids = funcionarios_visibles.values_list('delegacion_id', flat=True)
    programaciones_activas = ProgramacionPeriodo.objects.filter(
        estado=ProgramacionPeriodo.ESTADO_ACTIVO,
        delegacion_id__in=delegacion_ids,
    )
    periodos_programados = programaciones_activas.values_list('periodo_id', flat=True)
    periodos_con_programacion = ProgramacionPeriodo.objects.values_list('periodo_id', flat=True)
    periodos_legacy = Periodo.objects.filter(
        estado=Periodo.ESTADO_ACTIVO,
    ).exclude(pk__in=periodos_con_programacion).values_list('pk', flat=True)
    periodos = Periodo.objects.filter(
        Q(pk__in=periodos_programados) | Q(pk__in=periodos_legacy),
    ).distinct().order_by('-creado_en')
    periodo_id = request.GET.get('periodo', '')
    periodo = periodos.filter(pk=periodo_id).first() if periodo_id.isdigit() else None
    if periodo is None and not programaciones_activas.exists():
        periodo = periodos.first()
    consulta = request.GET.get('q', '').strip()
    modo = request.GET.get('modo') if request.GET.get('modo') in ('rol', 'columna') else 'rol'
    filas, _ = _filas_desempeno(request, periodo, consulta=consulta) if periodo else ([], 80)

    roles_disponibles = list(Rol.objects.filter(estado=True).order_by('nombre').values_list('nombre', flat=True))
    seleccionados = [r for r in request.GET.getlist('roles') if r in roles_disponibles]
    if seleccionados:
        filas = [
            fila for fila in filas
            if set(fila['roles_lista']) & set(seleccionados)
        ]

    if modo == 'columna':
        roles_columnas = seleccionados or sorted({
            role for fila in filas for role in fila['roles_lista']
        })
        page_obj, total = paginar(request, filas)
        roles_resumen = []
        filas_pagina = page_obj.object_list
    else:
        por_rol = {}
        roles_a_mostrar = seleccionados or sorted({
            role for fila in filas for role in fila['roles_lista']
        })
        for fila in filas:
            for rol_nombre in (set(fila['roles_lista']) & set(roles_a_mostrar)):
                grupo = por_rol.setdefault(rol_nombre, {'funcionarios': [], 'suma': 0.0})
                grupo['funcionarios'].append(fila)
                grupo['suma'] += fila['cumplimiento']
        roles_resumen = [
            {
                'rol': rol_nombre,
                'funcionarios': datos['funcionarios'],
                'promedio': round(datos['suma'] / len(datos['funcionarios']), 2),
            }
            for rol_nombre, datos in sorted(por_rol.items())
        ]
        page_obj, total = paginar(request, filas)
        roles_resumen = [
            {
                **grupo,
                'funcionarios': [
                    fila for fila in grupo['funcionarios']
                    if fila in page_obj.object_list
                ],
            }
            for grupo in roles_resumen
        ]
        roles_resumen = [grupo for grupo in roles_resumen if grupo['funcionarios']]
        roles_columnas = []
        filas_pagina = page_obj.object_list

    programaciones_metas = programaciones_activas
    if periodo is not None:
        programaciones_metas = programaciones_metas.filter(periodo=periodo)
    items_programados = list(
        ItemDesempeno.objects.filter(
            programacion__in=programaciones_metas,
            estado=True,
        ).select_related('funcionario', 'programacion')
    )
    acumulados_metas = {}
    ponderadores_funcionario = {}
    for item in items_programados:
        clave_funcionario = (item.funcionario_id, item.programacion_id)
        ponderadores_funcionario[clave_funcionario] = (
            ponderadores_funcionario.get(clave_funcionario, 0) + float(item.ponderador)
        )
    for item in items_programados:
        clave = (item.nombre, str(item.meta))
        fila = acumulados_metas.setdefault(clave, {
            'nombre': item.nombre,
            'meta_suma': 0.0,
            'avance_suma': 0.0,
            'cumplimiento_suma': 0.0,
            'ponderado_suma': 0.0,
            'cantidad': 0,
        })
        avance = float(item.avance or 0)
        meta = float(item.meta or 0)
        cumplimiento = avance / meta * 100 if meta else 0.0
        ponderador_total = ponderadores_funcionario[(item.funcionario_id, item.programacion_id)] or 100
        fila['meta_suma'] += meta
        fila['avance_suma'] += avance
        fila['cumplimiento_suma'] += cumplimiento
        fila['ponderado_suma'] += cumplimiento * float(item.ponderador) / ponderador_total
        fila['cantidad'] += 1
    metas = [
        {
            'nombre': fila['nombre'],
            'meta': round(fila['meta_suma'] / fila['cantidad'], 2),
            'avance_actual': round(fila['avance_suma'] / fila['cantidad'], 2),
            'porcentaje_cumplimiento': round(fila['cumplimiento_suma'] / fila['cantidad'], 2),
            'resultado_ponderado': round(fila['ponderado_suma'] / fila['cantidad'], 2),
        }
        for fila in acumulados_metas.values()
    ]
    if periodos_legacy:
        ids_periodos_legacy = [periodo.pk for periodo in periodos if periodo.pk in set(periodos_legacy)]
        if periodo is not None:
            ids_periodos_legacy = [periodo.pk] if periodo.pk in set(periodos_legacy) else []
        metas.extend(ItemMeta.objects.filter(periodo_id__in=ids_periodos_legacy, estado=True))
    return render(request, 'ficha_desempeno/tablero_global.html', {
        'roles_resumen': roles_resumen,
        'roles_columnas': roles_columnas,
        'roles_disponibles': roles_disponibles,
        'roles_seleccionados': seleccionados,
        'modo': modo,
        'filas': filas_pagina,
        'page_obj': page_obj,
        'periodo': periodo,
        'periodos': periodos,
        'periodo_seleccionado': str(periodo.pk) if periodo else '',
        'metas': metas,
        'total_funcionarios': total,
        'q': consulta,
    })


@role_permission_required('desempeno.adjust')
def crear_reconocimiento(request, funcionario_id):
    funcionario = get_object_or_404(_fichas_visibles(request), pk=funcionario_id)
    periodo = periodo_vigente(delegacion=funcionario.delegacion)
    if funcionario.delegacion_id is None or not _periodo_abierto(periodo):
        messages.error(request, 'No hay un período vigente y abierto para registrar el ajuste.')
        return redirect('ficha_personal_detalle', funcionario_id=funcionario.pk)
    form = ReconocimientoForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            periodo = _bloquear_periodo_vigente(funcionario)
            if not _periodo_abierto(periodo):
                messages.error(request, 'El período dejó de estar abierto; no se registró el ajuste.')
                return redirect('ficha_personal_detalle', funcionario_id=funcionario.pk)
            reconocimiento = form.save(commit=False)
            reconocimiento.funcionario = funcionario
            reconocimiento.periodo = periodo
            reconocimiento.programacion = getattr(periodo, 'programacion', None)
            reconocimiento.fecha = timezone.localdate()
            reconocimiento.registrado_por = request.user
            reconocimiento.save()
            registrar_evento(
                'Reconocimiento registrado', request=request,
                identificador_objetivo=str(reconocimiento.pk),
                valor_nuevo=f'{reconocimiento.tipo}: {reconocimiento.valor} pp',
            )
        messages.success(request, 'Reconocimiento registrado correctamente.')
        return guardado_ok(request, reverse('ficha_personal_detalle', kwargs={'funcionario_id': funcionario.pk}))
    if es_peticion_ajax(request):
        return respuesta_formulario(request, 'partials/modal_form_body.html', {
            'form': form, 'form_action': request.path, 'button_label': 'Registrar',
        })
    return render(request, 'loginApp/security_form.html', {
        'form': form,
        'title': f'Registrar reconocimiento a {funcionario.nombre}',
        'description': f'Registra un ajuste para {periodo.nombre}. El máximo por ajuste es 5 puntos porcentuales.',
        'button_label': 'Registrar',
        'secondary_url': 'ficha_personal_detalle',
        'secondary_url_args': [funcionario.pk],
        'secondary_label': 'Volver a la ficha',
    })


@role_permission_required('desempeno.adjust')
@require_http_methods(['GET', 'POST'])
def revertir_reconocimiento(request, funcionario_id, reconocimiento_id):
    funcionario = get_object_or_404(_fichas_visibles(request), pk=funcionario_id)
    reconocimiento = get_object_or_404(
        funcionario.reconocimientos.select_related('periodo', 'programacion'),
        pk=reconocimiento_id,
    )
    periodo = periodo_vigente(delegacion=funcionario.delegacion)
    form = ReversionReconocimientoForm(request.POST or None)
    if request.method == 'GET':
        if es_peticion_ajax(request):
            return respuesta_formulario(request, 'partials/modal_form_body.html', {
                'form': form, 'form_action': request.path, 'button_label': 'Revertir ajuste',
            })
        return render(request, 'loginApp/security_form.html', {
            'form': form,
            'title': f'Revertir ajuste de {funcionario.nombre}',
            'description': 'El ajuste original permanecerá en el historial y dejará de afectar el resultado.',
            'button_label': 'Revertir ajuste',
            'secondary_url': 'ficha_personal_detalle',
            'secondary_url_args': [funcionario.pk],
            'secondary_label': 'Volver a la ficha',
        })
    if not form.is_valid():
        if es_peticion_ajax(request):
            return respuesta_formulario(request, 'partials/modal_form_body.html', {
                'form': form, 'form_action': request.path, 'button_label': 'Revertir ajuste',
            })
        return render(request, 'loginApp/security_form.html', {
            'form': form,
            'title': f'Revertir ajuste de {funcionario.nombre}',
            'description': 'El ajuste original permanecerá en el historial y dejará de afectar el resultado.',
            'button_label': 'Revertir ajuste',
            'secondary_url': 'ficha_personal_detalle',
            'secondary_url_args': [funcionario.pk],
            'secondary_label': 'Volver a la ficha',
        })

    with transaction.atomic():
        periodo = _bloquear_periodo_vigente(funcionario)
        if not _periodo_abierto(periodo):
            messages.error(request, 'El período dejó de estar abierto; no se revirtió el ajuste.')
            return redirect('ficha_personal_detalle', funcionario_id=funcionario.pk)
        reconocimiento = Reconocimiento.objects.select_for_update().get(pk=reconocimiento.pk)
        programacion = getattr(periodo, 'programacion', None) if periodo is not None else None
        mismo_periodo = (
            _periodo_abierto(periodo)
            and reconocimiento.periodo_id == periodo.pk
            and reconocimiento.programacion_id == (programacion.pk if programacion else None)
        )
        if reconocimiento.revertido_en is not None:
            messages.error(request, 'Este ajuste ya fue revertido.')
            return redirect('ficha_personal_detalle', funcionario_id=funcionario.pk)
        if not mismo_periodo:
            messages.error(request, 'Solo se pueden revertir ajustes del período vigente y abierto.')
            return redirect('ficha_personal_detalle', funcionario_id=funcionario.pk)

        reconocimiento.revertido_en = timezone.now()
        reconocimiento.revertido_por = request.user
        reconocimiento.motivo_reversion = form.cleaned_data['motivo']
        reconocimiento.save(update_fields=['revertido_en', 'revertido_por', 'motivo_reversion'])
        registrar_evento(
            'Reconocimiento revertido', request=request,
            identificador_objetivo=str(reconocimiento.pk),
            valor_antiguo=f'{reconocimiento.valor} pp',
            valor_nuevo='0 pp',
        )
    messages.success(request, 'El ajuste fue revertido y permanece en el historial.')
    return guardado_ok(request, reverse('ficha_personal_detalle', kwargs={'funcionario_id': funcionario.pk}))
