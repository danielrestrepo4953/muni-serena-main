from urllib.parse import quote

from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse


def es_peticion_ajax(request):
    """True si la petición viene de la carga de formularios en modal (fetch)."""
    return request.headers.get('X-Requested-With') == 'XMLHttpRequest'


def redirigir_a_modal(request, destino, titulo='Formulario'):
    """Si se entra directo a un CRUD, vuelve a la lista y abre su modal.

    Devuelve ``None`` para peticiones AJAX o POST, que siguen su curso normal.
    """
    if request.method != 'GET' or es_peticion_ajax(request):
        return None
    url = (
        f'{reverse(destino)}?abrir_modal={quote(request.get_full_path())}'
        f'&abrir_titulo={quote(titulo)}'
    )
    return redirect(url)


def url_fragmento(request):
    """URL de la misma vista que devuelve solo el fragmento actualizable."""
    parametros = request.GET.copy()
    parametros['fragmento'] = '1'
    parametros.pop('abrir_modal', None)
    parametros.pop('abrir_titulo', None)
    return f'{request.path}?{parametros.urlencode()}'


def guardado_ok(request, redirect_url):
    """Respuesta tras guardar: JSON con destino si vino del modal, o redirección normal."""
    if es_peticion_ajax(request):
        return JsonResponse({'redirect': str(redirect_url)})
    return redirect(redirect_url)


def eliminado_ok(request, redirect_url, mensaje=''):
    """Respuesta tras eliminar: JSON si vino por fetch (eliminación dinámica), o redirección."""
    if es_peticion_ajax(request):
        return JsonResponse({'deleted': True, 'redirect': str(redirect_url), 'mensaje': mensaje})
    return redirect(redirect_url)


def respuesta_formulario(request, template, context, ok=False):
    """Devuelve el formulario para el modal: 200 al abrir, 400 si hay errores."""
    if ok:
        return render(request, template, context)
    status = 200 if request.method == 'GET' else 400
    return render(request, template, context, status=status)
