from django.urls import path

from . import views

urlpatterns = [
    path('', views.calificaciones_lista, name='calificaciones_lista'),
    path('crear/', views.crear_calificacion, name='crear_calificacion'),
    path('carga/', views.carga_masiva, name='carga_masiva'),
    path('<int:calificacion_id>/editar/', views.editar_calificacion, name='editar_calificacion'),
    path('<int:calificacion_id>/eliminar/', views.eliminar_calificacion, name='eliminar_calificacion'),
]
