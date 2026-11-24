from django.urls import path

from . import views


urlpatterns = [
    path('', views.calendario, name='calendario'),
    path('crear/', views.crear_trimestre, name='crear_trimestre'),
    path('<int:trimestre_id>/editar/', views.editar_trimestre, name='editar_trimestre'),
    path('<int:trimestre_id>/eliminar/', views.eliminar_trimestre, name='eliminar_trimestre'),
    path('<int:trimestre_id>/cerrar/', views.cerrar_trimestre, name='cerrar_trimestre'),
]
