from django.urls import path

from . import views


urlpatterns = [
	path('', views.programacion_individual_deprecada, name='programacion_lista'),
	path('global/', views.programacion_global, name='programacion_global'),
	path('<int:programacion_id>/editar/', views.programacion_individual_deprecada, name='editar_programacion'),
	path('<int:programacion_id>/iniciar/', views.programacion_individual_deprecada, name='iniciar_programacion'),
]