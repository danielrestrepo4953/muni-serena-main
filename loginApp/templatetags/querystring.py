from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def querystring_sin_pagina(context, parametro='page', parametro_por_pagina='per_page'):
    """Devuelve los filtros actuales sin los parámetros del paginador activo."""
    request = context.get('request')
    if request is None:
        return ''
    params = request.GET.copy()
    for clave in (parametro, parametro_por_pagina, 'social_fragmento'):
        params.pop(clave, None)
    return params.urlencode()
