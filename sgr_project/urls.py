from django.conf import settings
from django.contrib import admin
from django.urls import path, include

from sgr_project import views as site_views
from sgr_project.media_views import servir_media

urlpatterns = [
    path('.well-known/security.txt', site_views.security_txt, name='security_txt'),
    path('robots.txt', site_views.robots_txt, name='robots_txt'),
    path('', include('gestion_institucional.urls')),   # App 1 (Estudiante 2)
    path('desempeno/', include('ficha_desempeno.urls')),  # App 2 (Estudiante 2)
    path('actividades/', include('ficha_desempeno.urls_actividades')),  # Registro de Actividades (app aparte)
    path('actividades-app/', include('ActividadesApp.urls')),
    path('agenda/', include('agenda_colectiva.urls')),     # App 3 (Estudiante 1)
    path('social/', include('atencion_social.urls')),      # App 4 (Estudiante 1)
    path('evidencias/', include('evidenciasApp.urls')),    # App 5
    path('metas/programacion/', include('gestorPeriodosApp.urls')),
    path('metas/', include('configurarMetasApp.urls')),   # App 6
    path('auditoria/', include('auditoriaApp.urls')),     # App 7
    path('resumen-alcalde/', include('resumenAlcaldeApp.urls')),  # App 8
    path('login/', include('loginApp.urls')), # App 9
    path('usuarios/', include('usuariosCRUDApp.urls')),
    path('roles/', include('rolCRUDApp.urls')),  # App 11
    path('catalogos/', include('catalogosApp.urls')),
    path('atencion/', include('atencionCiudadanaApp.urls')),
    path('vecinos/', include('vecinosApp.urls')),
    path('reportes/', include('reportesApp.urls')),
    path('cartas/', include('correspondenciaApp.urls')),
    path('calendario/', include('calendarioApp.urls')),
    path('api/', include('apiApp.urls')),
    path('calificaciones/', include('calificacionesApp.urls')),
    # MEDIA sirve evidencias/adjuntos solo a cuentas autenticadas y de la misma delegación.
    path('media/<path:path>', servir_media, name='media'),
]

# Django Admin solo se registra en desarrollo local. En producción la ruta no
# existe, además de la defensa en profundidad de AdminAccessMiddleware.
if settings.DEBUG and getattr(settings, 'ENABLE_DJANGO_ADMIN', False):
    urlpatterns.append(path('admin/', admin.site.urls))

handler403 = 'sgr_project.views.error_403'
handler404 = 'sgr_project.views.error_404'
handler500 = 'sgr_project.views.error_500'
