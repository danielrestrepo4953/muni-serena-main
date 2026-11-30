from django.urls import path
from . import views

urlpatterns = [
    path('kanban/casos/sugerencias/', views.sugerir_casos_compromiso, name='sugerir_casos_compromiso'),
    path('kanban/', views.vista_tubo_tablero, name='tubo_tablero'),
    path('kanban/crear/', views.vista_crear_compromiso, name='crear_compromiso'),
    path('kanban/editar/<int:compromiso_id>/', views.vista_editar_compromiso, name='editar_compromiso'),
    path('kanban/eliminar/<int:compromiso_id>/', views.vista_eliminar_compromiso, name='eliminar_compromiso'),
    path('kanban/estado/<int:compromiso_id>/', views.vista_cambiar_estado, name='cambiar_estado'),
    path('kanban/comentarios/<int:compromiso_id>/', views.comentarios_compromiso, name='comentarios_compromiso'),
    path('kanban/actividades/<int:compromiso_id>/', views.vista_actividades_compromiso, name='compromisos_actividades'),
    path('kanban/reasignar/<int:compromiso_id>/', views.vista_reasignar_compromiso, name='reasignar_compromiso'),
    path('kanban/reenviar/<int:compromiso_id>/', views.reenviar_compromiso, name='reenviar_compromiso'),
    path('resumen/', views.vista_resumen_colectivo, name='resumen_colectivo'),
    path('calendario/', views.vista_calendario_agenda, name='agenda_calendario'),
]
