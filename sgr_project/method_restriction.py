from django.http import HttpResponseNotAllowed


class HttpMethodRestrictionMiddleware:
    """Rechaza métodos de diagnóstico que la aplicación no necesita."""

    DISALLOWED = {'TRACE', 'TRACK', 'CONNECT'}
    ALLOWED = ['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS']

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method in self.DISALLOWED:
            return HttpResponseNotAllowed(self.ALLOWED)
        return self.get_response(request)
