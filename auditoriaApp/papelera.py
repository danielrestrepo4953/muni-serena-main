"""Papelera: restauración y borrado definitivo de registros críticos."""

from django.db.models import ProtectedError
from django.shortcuts import render
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages
from django.views.decorators.http import require_POST

from auditoriaApp.services import registrar_evento
from rolCRUDApp.decorators import capability_required


def _etiqueta(obj):
    try:
        return str(obj)[:140]
    except Exception:
        return f'{obj._meta.verbose_name} #{obj.pk}'


def registro_recuperables():
    from ActividadesApp.models import Actividad
    from agenda_colectiva.models import Compromiso
    from atencionCiudadanaApp.models import AtencionCiudadana
    from atencion_social.models import AtencionCaso, CasoSocial
    from calificacionesApp.models import CalificacionTributaria
    from calendarioApp.models import Trimestre
    from correspondenciaApp.models import Carta
    from evidenciasApp.models import Evidencia
    from ficha_desempeno.models import ItemDesempeno
    from vecinosApp.models import JuntaVecinal, Vecino

    return [
        {'slug': 'compromisos', 'titulo': 'Compromisos', 'modelo': Compromiso},
        {'slug': 'casos', 'titulo': 'Casos sociales', 'modelo': CasoSocial},
        {'slug': 'atenciones-caso', 'titulo': 'Atenciones de casos', 'modelo': AtencionCaso},
        {'slug': 'actividades', 'titulo': 'Actividades', 'modelo': Actividad},
        {'slug': 'evidencias', 'titulo': 'Evidencias', 'modelo': Evidencia},
        {'slug': 'vecinos', 'titulo': 'Vecinos', 'modelo': Vecino},
        {'slug': 'juntas', 'titulo': 'Juntas vecinales', 'modelo': JuntaVecinal},
        {'slug': 'items-desempeno', 'titulo': 'Ítems de desempeño', 'modelo': ItemDesempeno},
        {'slug': 'cartas', 'titulo': 'Cartas', 'modelo': Carta},
        {'slug': 'atenciones-ciudadanas', 'titulo': 'Atenciones ciudadanas', 'modelo': AtencionCiudadana},
        {'slug': 'calificaciones', 'titulo': 'Calificaciones tributarias', 'modelo': CalificacionTributaria},
        {'slug': 'trimestres', 'titulo': 'Trimestres', 'modelo': Trimestre},
    ]


def _configuracion(slug):
    for configuracion in registro_recuperables():
        if configuracion['slug'] == slug:
            return configuracion
    return None


@capability_required('consultar_auditoria')
def papelera(request):
    grupos = []
    for configuracion in registro_recuperables():
        items = list(
            configuracion['modelo'].all_objects.filter(eliminado=True)
            .order_by('-eliminado_en')[:200]
        )
        if not items:
            continue
        grupos.append({
            'slug': configuracion['slug'],
            'titulo': configuracion['titulo'],
            'items': [
                {
                    'pk': item.pk,
                    'etiqueta': _etiqueta(item),
                    'eliminado_en': item.eliminado_en,
                    'eliminado_por': item.eliminado_por,
                }
                for item in items
            ],
        })
    return render(request, 'auditoriaApp/papelera.html', {'grupos': grupos})


@capability_required('consultar_auditoria')
@require_POST
def restaurar(request, modelo_slug, pk):
    configuracion = _configuracion(modelo_slug)
    if configuracion is None:
        messages.error(request, 'Tipo de registro no reconocido.')
        return redirect('papelera')
    obj = get_object_or_404(configuracion['modelo'].all_objects, pk=pk, eliminado=True)
    etiqueta = _etiqueta(obj)
    try:
        obj.restaurar()
    except ValidationError as error:
        messages.error(request, f'No se pudo restaurar {etiqueta}. {" ".join(error.messages)}')
        return redirect('papelera')
    except IntegrityError:
        messages.error(
            request,
            f'No se pudo restaurar {etiqueta}: otro registro activo usa los mismos datos únicos.',
        )
        return redirect('papelera')
    registrar_evento(
        'Registro restaurado desde papelera', request=request,
        identificador_objetivo=f'{modelo_slug}:{pk}', valor_nuevo=etiqueta,
    )
    messages.success(request, f'{etiqueta} restaurado correctamente.')
    return redirect('papelera')


@capability_required('consultar_auditoria')
@require_POST
def eliminar_definitivo(request, modelo_slug, pk):
    configuracion = _configuracion(modelo_slug)
    if configuracion is None:
        messages.error(request, 'Tipo de registro no reconocido.')
        return redirect('papelera')
    obj = get_object_or_404(configuracion['modelo'].all_objects, pk=pk, eliminado=True)
    etiqueta = _etiqueta(obj)
    try:
        obj.hard_delete()
    except ProtectedError:
        messages.error(
            request,
            f'No se puede borrar definitivamente {etiqueta}: otros registros dependen de él.',
        )
        return redirect('papelera')
    registrar_evento(
        'Registro borrado definitivamente', request=request,
        identificador_objetivo=f'{modelo_slug}:{pk}', valor_antiguo=etiqueta,
    )
    messages.success(request, f'{etiqueta} se borró definitivamente.')
    return redirect('papelera')
