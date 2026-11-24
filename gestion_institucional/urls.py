from django.urls import path
from . import views

urlpatterns = [
    path('', views.vista_inicio, name='inicio'),
    path('delegaciones/', views.vista_delegaciones, name='delegaciones_lista'),
    path('exportar/', views.exportar_delegaciones, name='exportar_delegaciones'),
    path('crear/', views.crear_delegacion, name='crear_delegacion'),
    path('<int:delegacion_id>/editar/', views.editar_delegacion, name='editar_delegacion'),
    path('<int:delegacion_id>/desactivar/', views.desactivar_delegacion, name='desactivar_delegacion'),
    path('<int:delegacion_id>/activar/', views.activar_delegacion, name='activar_delegacion'),
]
