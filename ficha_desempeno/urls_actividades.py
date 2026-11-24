from django.urls import path

from . import views

urlpatterns = [
    path('', views.actividades_lista, name='actividades_lista'),
    path('crear/', views.crear_actividad, name='crear_actividad'),
    path('<int:actividad_id>/editar/', views.editar_actividad, name='editar_actividad'),
    path('<int:actividad_id>/verificar/', views.verificar_actividad, name='verificar_actividad'),
    path('<int:actividad_id>/eliminar/', views.eliminar_actividad, name='eliminar_actividad'),
]
