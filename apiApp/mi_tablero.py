from django.http import JsonResponse

from ficha_desempeno.tablero_personal import (
    compromisos_del_tablero,
    contexto_tablero_personal,
    evidencias_del_tablero,
    tarjeta_evidencia_personal,
)
from ficha_desempeno.views import _resumen_personal

from .actividades import datos_periodo
from .permisos_desempeno import CONSULTAR
from .tubo_gestion import catalogo_paginado, endpoint


@endpoint('GET', permiso_base=CONSULTAR)
def resumen(request):
    funcionario, periodo = contexto_tablero_personal(request.user)
    delegacion = funcionario.delegacion if funcionario else None
    datos = {
        'ok': True,
        'estado': 'sin_funcionario' if funcionario is None else 'sin_periodo_vigente',
        'funcionario': {'id': funcionario.pk, 'nombre': funcionario.nombre} if funcionario else None,
        'delegacion': {'id': delegacion.pk, 'nombre': delegacion.nombre} if delegacion else None,
        'periodo': None,
        'desempeno': None,
        'items': [],
    }
    if periodo is not None:
        contexto = _resumen_personal(funcionario, periodo)
        desempeno = contexto['desempeno']
        items = list(funcionario.items_vigentes)
        datos['estado'] = 'disponible' if items else 'sin_items'
        datos['periodo'] = {
            **datos_periodo(periodo), 'programacion_id': getattr(getattr(periodo, 'programacion', None), 'pk', None),
        }
        datos['desempeno'] = {
            'cumplimiento_pct': desempeno['cumplimiento'] if items else None,
            'esperado_hoy_pct': desempeno['esperado_hoy'],
            'semaforo': {
                'codigo': {'success': 'verde', 'warning': 'ambar', 'danger': 'rojo'}[desempeno['color']],
                'etiqueta': desempeno['color_label'],
            } if items else None,
            'dias_totales_calendario': desempeno['dias_totales_base'],
            'dias_totales_ajustados': desempeno['dias_totales'],
            'dias_transcurridos': desempeno['dias_transcurridos'],
            'dias_restantes': desempeno['dias_restantes'],
            'ausencias': desempeno['ausencias'],
        }
        datos['items'] = [
            {'id': item.pk, 'nombre': item.nombre, 'meta': float(item.meta),
             'avance': item.avance, 'ponderador_pct': float(item.ponderador)}
            for item in items
        ]
    return JsonResponse(datos, headers={'Cache-Control': 'private, no-store'})


@endpoint('GET', permiso_base=CONSULTAR)
def compromisos(request):
    funcionario, periodo = contexto_tablero_personal(request.user)
    registros = compromisos_del_tablero(request.user, funcionario, periodo)
    return catalogo_paginado(request, registros, 20, lambda registro: {
        'id': registro.pk, 'folio': f'COMP-{registro.pk}', 'descripcion': registro.descripcion,
        'fecha_limite': registro.fecha_compromiso, 'estado': registro.estado, 'revision': registro.revision,
    })


@endpoint('GET', permiso_base=CONSULTAR)
def evidencias(request):
    funcionario, periodo = contexto_tablero_personal(request.user)
    registros = evidencias_del_tablero(request.user, funcionario, periodo)
    return catalogo_paginado(request, registros, 20, tarjeta_evidencia_personal)
