from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator

PER_PAGE = 10
PER_PAGE_OPCIONES = (10, 25, 50, 100)


def _opciones(por_defecto):
    return sorted({por_defecto, *PER_PAGE_OPCIONES})


def _por_pagina_solicitado(request, por_defecto, parametro='per_page'):
    """Lee el tamaño de página elegido y lo valida contra las opciones permitidas."""
    try:
        solicitado = int(request.GET.get(parametro) or por_defecto)
    except (TypeError, ValueError):
        return por_defecto
    return solicitado if solicitado in _opciones(por_defecto) else por_defecto


def paginar(request, queryset, per_page=PER_PAGE, parametro='page', parametro_por_pagina='per_page'):
    """Pagina un queryset conservando filtros.

    ``parametro`` permite paginar grupos independientes de una misma página
    (por ejemplo ``page_pendientes`` o ``page_aprobadas``).
    """
    paginator = Paginator(queryset, _por_pagina_solicitado(request, per_page, parametro_por_pagina))
    page_number = request.GET.get(parametro)
    try:
        page_obj = paginator.page(page_number)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages)
    # Rango acotado de páginas: con tablas grandes (miles de páginas) recorrer
    # `page_range` completo generaría miles de enlaces en cada render.
    page_obj.page_range_elided = paginator.get_elided_page_range(
        page_obj.number, on_each_side=2, on_ends=2,
    )
    page_obj.per_page_opciones = _opciones(per_page)
    page_obj.parametro_pagina = parametro
    page_obj.parametro_por_pagina = parametro_por_pagina
    return page_obj, paginator.count
