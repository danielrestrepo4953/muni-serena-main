from django.urls import path

from . import views

urlpatterns = [
    path('', views.vecinos_lista, name='vecinos_lista'),
    path('buscar/', views.buscar_vecinos, name='buscar_vecinos'),
    path('crear-rapido/', views.crear_vecino_rapido, name='crear_vecino_rapido'),
    path('crear/', views.crear_vecino, name='crear_vecino'),
    path('juntas/', views.juntas_lista, name='juntas_lista'),
    path('juntas/sugerir-vecinos/', views.sugerir_vecinos_directiva, name='sugerir_vecinos_directiva'),
    path('juntas/crear/', views.crear_junta, name='crear_junta'),
    path('juntas/<int:junta_id>/editar/', views.editar_junta, name='editar_junta'),
    path('juntas/<int:junta_id>/eliminar/', views.eliminar_junta, name='eliminar_junta'),
    path('<int:vecino_id>/editar/', views.editar_vecino, name='editar_vecino'),
    path('<int:vecino_id>/eliminar/', views.eliminar_vecino, name='eliminar_vecino'),
]
