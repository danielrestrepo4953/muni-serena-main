from django.urls import path

from . import views


urlpatterns = [
    path('', views.actividades_lista, name='actividades_app_lista'),
    path('opciones/', views.opciones_actividad, name='opciones_actividad'),
    path('crear/', views.crear_actividad, name='actividades_app_crear'),
    path('<int:actividad_id>/editar/', views.editar_actividad, name='actividades_app_editar'),
    path('<int:actividad_id>/eliminar/', views.eliminar_actividad, name='actividades_app_eliminar'),
    path('<int:actividad_id>/verificar/', views.verificar_actividad, name='actividades_app_verificar'),
    path('<int:actividad_id>/cerrar/', views.cerrar_actividad, name='actividades_app_cerrar'),
]
