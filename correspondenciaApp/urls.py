from django.urls import path

from . import views


urlpatterns = [
    path('', views.lista_cartas, name='lista_cartas'),
    path('kanban/', views.cartas_kanban, name='cartas_kanban'),
    path('crear/', views.crear_carta, name='crear_carta'),
    path('<int:carta_id>/editar/', views.editar_carta, name='editar_carta'),
    path('<int:carta_id>/estado/', views.cambiar_estado_carta, name='cambiar_estado_carta'),
    path('<int:carta_id>/eliminar/', views.eliminar_carta, name='eliminar_carta'),
]
