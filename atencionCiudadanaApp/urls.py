from django.urls import path

from . import views


urlpatterns = [
    path('', views.lista_atenciones, name='lista_atenciones'),
    path('exportar/', views.exportar_atenciones, name='exportar_atenciones'),
    path('crear/', views.crear_atencion, name='crear_atencion'),
    path('<int:atencion_id>/editar/', views.editar_atencion, name='editar_atencion'),
    path('<int:atencion_id>/eliminar/', views.eliminar_atencion, name='eliminar_atencion'),
]
