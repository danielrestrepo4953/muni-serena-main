from django.urls import path

from . import views
from . import papelera


urlpatterns = [
	path('', views.registros_auditoria, name='registros_auditoria'),
	path('papelera/', papelera.papelera, name='papelera'),
	path('papelera/<slug:modelo_slug>/<int:pk>/restaurar/', papelera.restaurar, name='papelera_restaurar'),
	path('papelera/<slug:modelo_slug>/<int:pk>/definitivo/', papelera.eliminar_definitivo, name='papelera_eliminar'),
	path('alertas/', views.lista_alertas, name='lista_alertas'),
	path('alertas/<int:alerta_id>/leer/', views.marcar_alerta, name='marcar_alerta'),
	path('comentarios/crear/', views.agregar_comentario, name='agregar_comentario'),
]
