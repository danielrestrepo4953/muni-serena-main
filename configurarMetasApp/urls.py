from django.urls import path

from . import views


urlpatterns = [
    path('', views.periodos_lista, name='periodos_lista'),
    path('comparar/', views.comparar_periodos, name='comparar_periodos'),
	path('exportar/', views.exportar_periodos, name='exportar_periodos'),
	path('crear/', views.crear_periodo, name='crear_periodo'),
	path('editar/<int:periodo_id>/', views.editar_periodo, name='editar_periodo'),
	path('<int:periodo_id>/items/agregar/', views.agregar_item, name='agregar_item'),
	path('eliminar/<int:periodo_id>/', views.eliminar_periodo, name='eliminar_periodo'),
]
